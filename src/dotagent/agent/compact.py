"""Context management: token estimates, trimming of stale output and repair of broken tool pairing."""

from bisect import bisect_left
from collections.abc import Mapping, Sequence

from dotagent.core.jsonutil import dumps_compact
from dotagent.core.text import CHARS_PER_TOKEN, redact_secrets, truncate_middle
from dotagent.llm.types import Message, ToolCall, ToolSpec

# Characters per token in the estimate; the loop calibrates the estimate against the provider's own counts.
_TOKENS_PER_IMAGE: int = 1400
_OLD_RESULT_CHARS: int = 700
_OMITTED_IMAGE_NOTE: str = "\n[screenshot omitted: it is out of date]"
_TRANSCRIPT_RESULT_CHARS: int = 1500
_MISSING_RESULT: str = "[no result was recorded: the run was interrupted before this tool finished]"
# A line of :func:`render_recent_steps`: a call's arguments, the start of a result and of what the model wrote.
_STEP_CALL_CHARS: int = 300
_STEP_RESULT_CHARS: int = 400
_STEP_TEXT_CHARS: int = 600


def estimate_tokens(messages: Sequence[Message], tools: Sequence[ToolSpec]) -> int:
    """A cheap overestimate of the prompt size; calibrated against provider usage by the caller."""
    characters: int = sum(len(dumps_compact(tool.model_dump(mode="json"))) for tool in tools)
    images: int = 0
    for message in messages:
        characters += len(message.content) + len(message.thinking or "")
        for call in message.tool_calls:
            characters += len(call.name) + len(dumps_compact(call.arguments))
        images += len(message.images)
    return round(characters / CHARS_PER_TOKEN) + images * _TOKENS_PER_IMAGE


def drop_old_images(messages: Sequence[Message], keep_recent: int) -> list[Message]:
    """Keep only the newest ``keep_recent`` images; older ones become a short note in the message text."""
    holders: list[int] = [index for index, message in enumerate(messages) if message.images]
    stale: set[int] = set(holders[: max(0, len(holders) - keep_recent)])
    return [
        message.model_copy(update={"images": (), "content": message.content + _OMITTED_IMAGE_NOTE})
        if index in stale
        else message
        for index, message in enumerate(messages)
    ]


def kept_as(message: Message, original: Message) -> bool:
    """Whether ``message`` is ``original`` as :func:`drop_old_images` may have left it: the same, or with its images
    dropped into a short note."""
    if message == original:
        return True
    return bool(original.images) and message == original.model_copy(
        update={"images": (), "content": original.content + _OMITTED_IMAGE_NOTE}
    )


def shrink_old_tool_results(messages: Sequence[Message], keep_recent: int) -> list[Message]:
    """Truncate tool output that is older than the newest ``keep_recent`` tool messages."""
    results: list[int] = [index for index, message in enumerate(messages) if message.role == "tool"]
    stale: set[int] = set(results[: max(0, len(results) - keep_recent)])
    return [
        message.model_copy(update={"content": truncate_middle(message.content, _OLD_RESULT_CHARS)})
        if index in stale and len(message.content) > _OLD_RESULT_CHARS
        else message
        for index, message in enumerate(messages)
    ]


def shown_key(message: Message) -> tuple[str, str]:
    """What binds words shown next to a tool message to it (item 1192): its call's id and its text. An id alone is
    unique within one reply only, as some providers name every call of every reply alike."""
    return (message.tool_call_id or "", message.content)


def with_shown(messages: Sequence[Message], shown: Mapping[tuple[str, str], str], keep_recent: int) -> list[Message]:
    """``messages`` as a step's request carries them, with the words ``shown`` (by :func:`shown_key`) next to the
    results they came with (item 1192: the lessons saved while reading outside content, which the chat stores
    nowhere), on the newest ``keep_recent`` tool messages alone, which trimming leaves whole: as a result grows old,
    its words go."""
    if not shown:
        return list(messages)
    results: list[int] = [index for index, message in enumerate(messages) if message.role == "tool"]
    recent: set[int] = set(results[max(0, len(results) - keep_recent) :])
    # The first result of a key alone: two calls that a provider named alike and that read the same text share their
    # key, and the words were handed with the first, as a lesson is handed once to a run.
    first: dict[tuple[str, str], int] = {}
    for index in sorted(recent):
        first.setdefault(shown_key(messages[index]), index)
    return [
        message.model_copy(update={"content": f"{message.content}\n\n{shown[shown_key(message)]}"})
        if index in recent and first.get(shown_key(message)) == index and shown_key(message) in shown
        else message
        for index, message in enumerate(messages)
    ]


def last_settled(messages: Sequence[Message], keep_recent_results: int, keep_recent_images: int) -> int | None:
    """The index of the last of ``messages`` that trimming leaves as it is in the steps to come (item 237): the one
    before the oldest of the newest ``keep_recent_results`` tool messages and the newest ``keep_recent_images``
    messages with images, which a later step may shorten or strip. ``None`` when nothing comes before them."""
    results: list[int] = [index for index, message in enumerate(messages) if message.role == "tool"]
    holders: list[int] = [index for index, message in enumerate(messages) if message.images]
    open_ones: list[int] = [
        *results[max(0, len(results) - keep_recent_results) :],
        *holders[max(0, len(holders) - keep_recent_images) :],
    ]
    first_open: int = min(open_ones, default=len(messages))
    return first_open - 1 if first_open > 0 else None


def before_shortening(messages: Sequence[Message], keep_recent_results: int) -> int | None:
    """The index of the message before the oldest tool result that a step past the elision point will still shorten:
    one older than the newest ``keep_recent_results`` tool messages and longer than :func:`shrink_old_tool_results`
    leaves one (item 2636). Old output is shortened only once a run passes the elision point, all of it at once, so
    such a result can stand old and whole for many steps before it is cut, further back than Anthropic looks from the
    step's other marks. ``None`` when there is none, or nothing before it."""
    results: list[int] = [index for index, message in enumerate(messages) if message.role == "tool"]
    stale: list[int] = results[: max(0, len(results) - keep_recent_results)]
    first: int | None = next((index for index in stale if len(messages[index].content) > _OLD_RESULT_CHARS), None)
    return None if first is None or first == 0 else first - 1


def repair_history(messages: Sequence[Message]) -> list[Message]:
    """Make tool calls and tool results pair up again, as providers require.

    A tool result whose call is missing is dropped; a call without a result gets a placeholder result
    directly after its assistant message.
    """
    repaired: list[Message] = []
    open_calls: dict[str, Message] = {}
    pending: list[Message] = []

    def flush_pending() -> None:
        for call_id, owner in open_calls.items():
            call_name: str = next(call.name for call in owner.tool_calls if call.id == call_id)
            repaired.append(
                Message(
                    role="tool",
                    content=_MISSING_RESULT,
                    images=(),
                    tool_calls=(),
                    tool_call_id=call_id,
                    tool_name=call_name,
                    thinking=None,
                    raw=(),
                    raw_origin=None,
                )
            )
        open_calls.clear()
        repaired.extend(pending)
        pending.clear()

    for message in messages:
        if message.role == "tool":
            if message.tool_call_id is not None and message.tool_call_id in open_calls:
                repaired.append(message)
                del open_calls[message.tool_call_id]
            continue
        if open_calls:
            flush_pending()
        repaired.append(message)
        if message.role == "assistant" and message.tool_calls:
            open_calls = {call.id: message for call in message.tool_calls}
    if open_calls:
        flush_pending()
    return repaired


def pending_calls(messages: Sequence[Message]) -> tuple[ToolCall, ...]:
    """The calls of the newest assistant message that have no result, when only tool results follow that message: the
    calls a run was making when it was cut off. A run stores the results of a step once the whole step is over, and
    when a stop cuts the step those of the calls that had ended (item 159), so a stop leaves here the calls that had not
    ended, and a crash all of the step's calls, also those that finished. Empty when a message of another role follows,
    since the conversation went on from there."""
    start: int = len(messages)
    while start > 0 and messages[start - 1].role == "tool":
        start -= 1
    if start == 0 or messages[start - 1].role != "assistant":
        return ()
    answered: set[str | None] = {message.tool_call_id for message in messages[start:]}
    return tuple(call for call in messages[start - 1].tool_calls if call.id not in answered)


def split_for_summary(messages: Sequence[Message], max_tail_tokens: int) -> tuple[list[Message], list[Message]]:
    """Split into (older part to summarise, recent part to keep) at a point that never separates a tool exchange.

    The recent part is the newest messages that come to at most ``max_tail_tokens`` estimated tokens, however many
    they are (item 155), but never less than the newest exchange: the newest assistant message and what follows it. A
    history without one has nothing to summarise.
    """
    newest: int = max((index for index, message in enumerate(messages) if message.role == "assistant"), default=0)
    # The earliest cut whose tail fits: a later cut keeps fewer messages, so the estimate only falls as the cut moves
    # on.
    cut: int = bisect_left(
        range(len(messages) + 1), True, key=lambda start: estimate_tokens(messages[start:], ()) <= max_tail_tokens
    )
    while cut < newest and messages[cut].role == "tool":
        cut += 1
    cut = min(cut, newest)
    return list(messages[:cut]), list(messages[cut:])


def render_transcript(messages: Sequence[Message]) -> str:
    """A plain-text rendering of messages for the summariser; tool output is shortened."""
    lines: list[str] = []
    for message in messages:
        if message.role == "assistant":
            if message.content:
                lines.append(f"ASSISTANT: {message.content}")
            for call in message.tool_calls:
                lines.append(f"ASSISTANT CALLS {call.name}: {truncate_middle(dumps_compact(call.arguments), 500)}")
        elif message.role == "tool":
            lines.append(
                f"TOOL RESULT ({message.tool_name}): {truncate_middle(message.content, _TRANSCRIPT_RESULT_CHARS)}"
            )
        else:
            lines.append(f"{message.role.upper()}: {message.content}")
    return "\n".join(lines)


def _step_lines(message: Message) -> list[str]:
    """The lines of :func:`render_recent_steps` for one message, each masked before it is shortened, so that a cut
    never leaves a part of a secret too short to be recognised."""
    if message.role == "assistant":
        text: list[str] = [f"ASSISTANT: {message.content}"] if message.content else []
        calls: list[str] = [
            truncate_middle(
                redact_secrets(f"ASSISTANT CALLS {call.name}: {dumps_compact(call.arguments)}"), _STEP_CALL_CHARS
            )
            for call in message.tool_calls
        ]
        return [truncate_middle(redact_secrets(line), _STEP_TEXT_CHARS) for line in text] + calls
    if message.role == "tool":
        return [
            truncate_middle(redact_secrets(f"TOOL RESULT ({message.tool_name}): {message.content}"), _STEP_RESULT_CHARS)
        ]
    return [truncate_middle(redact_secrets(f"{message.role.upper()}: {message.content}"), _STEP_TEXT_CHARS)]


def _left_out_note(count: int) -> str:
    return f"[the {count} oldest lines of this run are left out here; the plan says what was done before]"


def render_recent_steps(messages: Sequence[Message], max_chars: int) -> str:
    """The newest steps of a run that fit ``max_chars``, for the judge of a checkpoint (item 1132): every call with its
    arguments, the start of each result and of what the model wrote, one shortened line each, secrets masked. Whole
    lines are left out, the oldest first, and a first line says how many: a run's progress is in its steps, and the
    transcript cut in the middle at 30,000 characters had taken out the steps where the work was done (the judge said
    no call had applied a branch protection five minutes after the run applied it, and that no mail had been deleted
    after ten were moved to the trash)."""
    lines: list[str] = [line for message in messages for line in _step_lines(message)]
    whole: str = "\n".join(lines)
    if len(whole) <= max_chars:
        return whole
    # Room for the note at its longest and its line break, so the text with it stays within ``max_chars``.
    room: int = max_chars - len(_left_out_note(len(lines))) - 1
    kept: list[str] = []
    size: int = 0
    for line in reversed(lines):
        size += len(line) + 1
        if size > room:
            break
        kept.append(line)
    return "\n".join([_left_out_note(len(lines) - len(kept)), *reversed(kept)])
