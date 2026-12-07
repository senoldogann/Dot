"""The bridge from the voice to Dot's runs (item 2652): Cadence's ``work(request, on_status) -> str``.

A request the voice model hands over is posted in the Talk session's chat as the chat's composer posts a message: with
the choices the chat keeps (its mode, model, effort and approval mode), as a run of the source ``voice``, or queued
behind a run at work there. While it runs, each step is told to the voice as its kind's fixed phrase and a wait for the
owner's yes as one fixed line (:mod:`dotagent.voice.talk_words`); the bridge holds nothing that could answer an
approval. When the run ends, the speakable form of its answer, masked of the secrets Dot holds, is the call's answer.

A cancelled call (Gemini dropped it, the socket closed, the session ended) only detaches the voice: the run goes on and
its answer is in the chat, as a typed run's is when its page closes. Only Dot's own Stop stops a run.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable

from dotagent.agent.manager import RunManager, message_words
from dotagent.agent.mode_words import resolve_mode_with_reason
from dotagent.core.errors import RunConflict
from dotagent.core.logs import get_logger
from dotagent.core.text import redact_known
from dotagent.events import EventBus, Subscription
from dotagent.secrets import known_secrets
from dotagent.server import VOICE_SOURCE
from dotagent.store.db import Store
from dotagent.store.models import NO_PICKS, ChatChoices, EventRecord, RunRecord
from dotagent.voice.talk_words import TalkWords, answer_line, step_line

log = get_logger(__name__)

# ``on_status(line)``: a progress line for the voice, which Cadence times by silence.
type StatusSink = Callable[[str], Awaitable[None]]

# The choices of a chat that keeps none: as the composer starts one.
NO_CHOICES: ChatChoices = ChatChoices(
    mode="auto", model=None, effort=None, speed="standard", approvals=None, goal_mode=None
)
_FOLLOWED: frozenset[str] = frozenset({"run_started", "tool_call", "approval_requested"})


class TalkBridge:
    """The work of one Talk session, in the chat ``thread_id``; ``chars`` is how long an answer the voice is given."""

    def __init__(
        self, manager: RunManager, store: Store, bus: EventBus, thread_id: str, words: TalkWords, chars: int
    ) -> None:
        self._manager: RunManager = manager
        self._store: Store = store
        self._bus: EventBus = bus
        self._thread_id: str = thread_id
        self._words: TalkWords = words
        self._chars: int = chars
        # The calls of the voice at work now: a session with one open is not idle.
        self.open_calls: int = 0

    async def work(self, request: str, on_status: StatusSink | None) -> str:
        """Start the run of ``request`` and answer what it came to."""
        self.open_calls += 1
        try:
            return await self._work(request, on_status)
        finally:
            self.open_calls -= 1

    async def _work(self, request: str, on_status: StatusSink | None) -> str:
        choices: ChatChoices = await self._store.chat_choices(self._thread_id) or NO_CHOICES
        # The run's queued event keeps what was asked and why it gave this mode (item 2579).
        mode, mode_audit = resolve_mode_with_reason(choices.mode, request)
        goal_mode: bool | None = None if mode == "chat" else choices.goal_mode
        family: set[str] = set()
        called: float = time.monotonic()
        async with self._bus.subscribe_family(family) as feed:
            try:
                run: RunRecord = await self._manager.start_picked(
                    request,
                    mode,
                    choices.model,
                    self._thread_id,
                    VOICE_SOURCE,
                    None,
                    choices.effort,
                    choices.speed,
                    None,
                    choices.approvals,
                    goal_mode,
                    (),
                    NO_PICKS,
                    owner_words=message_words(request, VOICE_SOURCE),
                    mode_audit=mode_audit,
                )
            except RunConflict:
                await self._manager.queue(
                    self._thread_id,
                    request,
                    (),
                    mode,
                    choices.model,
                    choices.effort,
                    choices.speed,
                    None,
                    NO_PICKS,
                    choices.approvals,
                    goal_mode,
                    None,
                    VOICE_SOURCE,
                    mode_audit=mode_audit,
                )
                log.info("voice_work_queued", chat=self._thread_id, chars=len(request))
                return self._words.queued
            family.add(run.id)
            log.info("voice_work_called", chat=self._thread_id, run_id=run.id, chars=len(request))
            ended: RunRecord = await self._follow(run.id, feed, on_status, called)
        result: str | None = ended.result
        if result is not None:
            secrets: tuple[str, ...] = await asyncio.to_thread(known_secrets, filled=True)
            result = redact_known(result, secrets)
        log.info("voice_work_answered", run_id=ended.id, status=ended.status, s=round(time.monotonic() - called, 1))
        return answer_line(ended.status, result, self._words, self._chars)

    async def _follow(self, run_id: str, feed: Subscription, on_status: StatusSink | None, called: float) -> RunRecord:
        """Tell the voice what the run does until it ends, and return it ended."""
        ending: asyncio.Task[RunRecord] = asyncio.create_task(self._manager.wait(run_id))
        event_next: asyncio.Task[EventRecord] = asyncio.create_task(feed.queue.get())
        try:
            while True:
                done, _ = await asyncio.wait({event_next, ending}, return_when=asyncio.FIRST_COMPLETED)
                if ending in done:
                    return ending.result()
                await self._tell(event_next.result(), run_id, on_status, called)
                event_next = asyncio.create_task(feed.queue.get())
        finally:
            # Own the waiters, not the run. Drain both before leaving the subscription, including on disconnect.
            event_next.cancel()
            ending.cancel()
            await asyncio.gather(event_next, ending, return_exceptions=True)

    async def _tell(self, event: EventRecord, run_id: str, on_status: StatusSink | None, called: float) -> None:
        if event.kind not in _FOLLOWED:
            return
        if event.kind == "run_started":
            if event.run_id == run_id:
                log.info("voice_work_started", run_id=run_id, start_ms=round((time.monotonic() - called) * 1000))
            return
        line: str | None = (
            self._words.approval
            if event.kind == "approval_requested"
            else step_line(str(event.data.get("tool", "")), self._words)
        )
        if line is not None and on_status is not None:
            await on_status(line)
