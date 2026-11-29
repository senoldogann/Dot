"""The owner's own posts as tasks (item 2144): a post or a comment the owner writes on X or LinkedIn from their own
account, holding the trigger they chose ("@Dot" by default), becomes a message in a chat "From X" or "From LinkedIn".

What the owner sets (Settings › Channels on the Mac, Settings › Your posts on the phone) and what the looks keep are
one JSON book in the store's key/value table, read and written whole and atomically (:func:`change_book`): the switch
(off until the owner turns it on), their handle on each, the trigger and how often Dot looks; for each platform what
its last look came to and the posts it has handled; and a record of every post taken, with its address and the run it
started.

The rules that hold, pure here and tested: a post is the owner's only when its own header names the owner's handle
(:func:`owners_mentions`); words another account wrote are never a task, whatever they say. The owner's words go to the
run as their message (:func:`task_words`); what the post links to is read by the run with its own tools, so it is
outside content, tainted as any page. A post is handled once: its id is written down before the run starts."""

import re
from collections.abc import Callable, Sequence
from typing import Literal
from urllib.parse import unquote, urlsplit

from pydantic import Field, ValidationError

from dotagent.core.errors import InvalidValueError, StoreError
from dotagent.core.types import FrozenModel
from dotagent.proactive.mention_pages import Platform, Post
from dotagent.store.db import Store

# The key of the kv table that holds the book (:class:`MentionsBook`), and the prefix of each platform's chat id.
MENTIONS_KEY: str = "proactive.mentions"
MENTIONS_CHAT_KEY: str = "proactive.mentions.chat."
PLATFORMS: tuple[Platform, ...] = ("x", "linkedin")
CHAT_TITLES: dict[Platform, str] = {"x": "From X", "linkedin": "From LinkedIn"}
PLATFORM_NAMES: dict[Platform, str] = {"x": "X", "linkedin": "LinkedIn"}
DEFAULT_TRIGGER: str = "@Dot"
DEFAULT_MINUTES: int = 5
LEAST_MINUTES: int = 2
MOST_MINUTES: int = 120
TRIGGER_CHARS: int = 40
# The posts a platform keeps as handled: a profile page shows a few dozen, so far more than one look reaches.
SEEN_KEPT: int = 500
# The posts taken that the page lists, the newest first.
PICKED_KEPT: int = 50
_X_HOSTS: frozenset[str] = frozenset({"x.com", "www.x.com", "twitter.com", "www.twitter.com", "mobile.twitter.com"})
_X_HANDLE: re.Pattern[str] = re.compile(r"[A-Za-z0-9_]{1,15}")
_LINKEDIN_ID: re.Pattern[str] = re.compile(r"[^\s/?#]{3,100}")
type LookEnd = Literal["primed", "looked", "failed"]


class MentionSettings(FrozenModel):
    """What the owner sets: whether Dot looks at all (off until they switch it on), their X handle and LinkedIn public
    id (empty: that platform is not looked at), the trigger a post must hold, and the minutes between two looks."""

    enabled: bool = False
    x_handle: str = ""
    linkedin_handle: str = ""
    trigger: str = DEFAULT_TRIGGER
    minutes: int = Field(default=DEFAULT_MINUTES, ge=LEAST_MINUTES, le=MOST_MINUTES)


class MentionsRequest(FrozenModel):
    """The settings as the page sends them, the whole of them; checked by :func:`checked_settings`."""

    enabled: bool
    x_handle: str = Field(max_length=200)
    linkedin_handle: str = Field(max_length=300)
    trigger: str = Field(max_length=TRIGGER_CHARS)
    minutes: int = Field(ge=LEAST_MINUTES, le=MOST_MINUTES)


class PlatformState(FrozenModel):
    """What a platform keeps between its looks: the handle its first look was made for (another handle looks afresh),
    whether that look is made, the moment the owner switched it on or changed the handle or the trigger (``since``; None
    in a book kept before it was recorded), the ids of the posts handled, the oldest first, and how its last look went
    (``error`` None when it did not fail). The first look takes as handled the owner's posts made before ``since`` and
    runs those made after it (:func:`first_look`)."""

    handle: str = ""
    primed: bool = False
    since: float | None = None
    seen: tuple[str, ...] = ()
    looked_at: float | None = None
    next_look_at: float = 0.0
    error: str | None = None
    error_at: float | None = None
    last: str = ""


class Picked(FrozenModel):
    """A post taken as a task: where it is, when it was taken, and the chat and run it went to (``run_id`` None while
    it waits in the chat's queue; ``error`` why it started nothing)."""

    platform: Platform
    post_id: str
    url: str
    text: str
    at: float
    thread_id: str | None
    run_id: str | None
    error: str | None


class MentionsBook(FrozenModel):
    settings: MentionSettings = MentionSettings()
    x: PlatformState = PlatformState()
    linkedin: PlatformState = PlatformState()
    picked: tuple[Picked, ...] = ()


class PlatformView(FrozenModel):
    """A platform as the page shows it."""

    platform: Platform
    handle: str
    primed: bool
    looked_at: float | None
    next_look_at: float | None
    error: str | None
    error_at: float | None
    last: str


class MentionsView(FrozenModel):
    """The page: the settings, each platform's looks, and the posts taken, the newest first."""

    settings: MentionSettings
    platforms: tuple[PlatformView, ...]
    picked: tuple[Picked, ...]


def state_of(book: MentionsBook, platform: Platform) -> PlatformState:
    return book.x if platform == "x" else book.linkedin


def handle_of(settings: MentionSettings, platform: Platform) -> str:
    return settings.x_handle if platform == "x" else settings.linkedin_handle


def with_state(book: MentionsBook, platform: Platform, state: PlatformState) -> MentionsBook:
    return book.model_copy(update={platform: state})


def mentions_view(book: MentionsBook) -> MentionsView:
    return MentionsView(
        settings=book.settings,
        platforms=tuple(
            PlatformView(
                platform=platform,
                handle=handle_of(book.settings, platform),
                primed=state_of(book, platform).primed,
                looked_at=state_of(book, platform).looked_at,
                next_look_at=state_of(book, platform).next_look_at
                if book.settings.enabled and handle_of(book.settings, platform)
                else None,
                error=state_of(book, platform).error,
                error_at=state_of(book, platform).error_at,
                last=state_of(book, platform).last,
            )
            for platform in PLATFORMS
        ),
        picked=tuple(reversed(book.picked)),
    )


def x_handle(text: str) -> str:
    """The X handle ``text`` names, without its ``@``: a handle, ``@handle`` or a profile's address, with its scheme or
    without (``x.com/handle``). Empty stays empty.
    Raises :class:`InvalidValueError` for anything else."""
    stripped: str = text.strip()
    if stripped == "":
        return ""
    hosted: bool = "://" in stripped or stripped.split("/")[0].casefold() in _X_HOSTS
    parts = urlsplit(
        (stripped if "://" in stripped else f"https://{stripped}")
        if hosted
        else f"https://x.com/{stripped.removeprefix('@')}"
    )
    if parts.hostname not in _X_HOSTS:
        raise InvalidValueError("that is not an X handle or profile address", {"handle": stripped[:80]})
    name: str = parts.path.strip("/").split("/")[0].removeprefix("@")
    if name == "":
        raise InvalidValueError("an X profile address is x.com/<handle>", {"handle": stripped[:80]})
    if _X_HANDLE.fullmatch(name) is None:
        raise InvalidValueError("an X handle is 1 to 15 letters, digits or underscores", {"handle": stripped[:80]})
    return name


def linkedin_handle(text: str) -> str:
    """The LinkedIn public id ``text`` names: the id itself or the profile's address (``linkedin.com/in/<id>``). Empty
    stays empty. Raises :class:`InvalidValueError` for anything else."""
    stripped: str = text.strip()
    if stripped == "":
        return ""
    if "linkedin.com" in stripped or stripped.startswith("/in/"):
        parts = urlsplit(stripped if "://" in stripped or stripped.startswith("/") else f"https://{stripped}")
        pieces: list[str] = [piece for piece in parts.path.split("/") if piece]
        if len(pieces) < 2 or pieces[0] != "in":
            raise InvalidValueError("a LinkedIn profile address is linkedin.com/in/<id>", {"handle": stripped[:80]})
        stripped = unquote(pieces[1])
    if _LINKEDIN_ID.fullmatch(stripped) is None:
        raise InvalidValueError("that is not a LinkedIn profile id", {"handle": stripped[:80]})
    return stripped


def checked_settings(request: MentionsRequest) -> MentionSettings:
    """``request`` as settings: the handles as the pages write them, the trigger trimmed. Raises
    :class:`InvalidValueError` for a trigger that is empty or holds a space, and for switching on with no handle."""
    trigger: str = request.trigger.strip()
    if trigger == "" or any(char.isspace() for char in trigger):
        raise InvalidValueError("the trigger is one word, such as @Dot", {"trigger": trigger[:TRIGGER_CHARS]})
    settings: MentionSettings = MentionSettings(
        enabled=request.enabled,
        x_handle=x_handle(request.x_handle),
        linkedin_handle=linkedin_handle(request.linkedin_handle),
        trigger=trigger,
        minutes=request.minutes,
    )
    if settings.enabled and settings.x_handle == "" and settings.linkedin_handle == "":
        raise InvalidValueError("give your X handle or your LinkedIn profile first", {})
    return settings


def has_trigger(text: str, trigger: str) -> bool:
    """Whether ``text`` holds ``trigger`` as a word of its own, in any case: ``@Dot`` is in "@dot review this" and
    "ask @Dot." and "Great idea.@Dot", but not in "@Dotty", "me@dot" or "şenol@Dot"."""
    # A trigger that starts with a mark (``@Dot``) is not part of an address before it (``me@dot``): a letter, a digit,
    # an underscore or another ``@`` may not stand right before it; a full stop may ("Great idea.@Dot").
    # Any letter counts, a Turkish one too ("şenol@Dot" is an address, not the trigger): ``\w`` is Unicode's.
    before: str = r"\w" if trigger[:1] and re.fullmatch(r"\w", trigger[:1]) is not None else r"[\w@]"
    pattern: str = rf"(?<!{before}){re.escape(trigger)}(?!\w)"
    return re.search(pattern, text, flags=re.IGNORECASE) is not None


def same_account(platform: Platform, author: str, handle: str) -> bool:
    """Whether ``author`` (as a post's header names it) is the owner's ``handle``: X handles in any case, LinkedIn ids
    as written, decoded and in any case."""
    if handle == "":
        return False
    if platform == "x":
        return author.casefold() == handle.casefold()
    return unquote(author).casefold() == unquote(handle).casefold()


def owners_mentions(posts: Sequence[Post], platform: Platform, handle: str, trigger: str) -> tuple[Post, ...]:
    """The posts of ``posts`` the owner wrote that hold the trigger, the oldest first (a profile lists the newest
    first), each once. A post any other account wrote is left out, whatever its words."""
    found: list[Post] = []
    for post in reversed(posts):
        if post.platform != platform or not same_account(platform, post.author, handle):
            continue
        if has_trigger(post.text, trigger) and all(post.id != kept.id for kept in found):
            found.append(post)
    return tuple(found)


def task_words(post: Post) -> str:
    """The message a post becomes: the owner's words as they wrote them, then where the post is and what it links to.
    The run reads what it links to with its own tools, as outside content."""
    where: str = PLATFORM_NAMES[post.platform]
    lines: list[str] = [post.text, "", f"(Your post on {where}, where you asked this: {post.url})"]
    if post.links:
        lines.append("Its links: " + " ".join(post.links))
    return "\n".join(lines)


def first_look(mentions: Sequence[Post], since: float | None, now: float) -> tuple[tuple[Post, ...], tuple[Post, ...]]:
    """The owner's posts with the trigger a first look found, split into those it takes as handled and those it runs:
    a post made after ``since`` (the owner switched it on, or changed the handle or the trigger) and not after ``now``
    runs; one made before, or at a moment that cannot be (later than the look), is handled and never run. With no
    ``since`` every post is handled."""
    fresh: tuple[Post, ...] = tuple(post for post in mentions if since is not None and since < post.posted_at <= now)
    return tuple(post for post in mentions if post not in fresh), fresh


def kept_seen(before: tuple[str, ...], ids: Sequence[str]) -> tuple[str, ...]:
    """``before`` with ``ids`` added at the end, each once, the oldest let go past :data:`SEEN_KEPT`."""
    added: tuple[str, ...] = (*before, *(one for one in dict.fromkeys(ids) if one not in before))
    return added[-SEEN_KEPT:]


def _read(kept: str | None) -> MentionsBook:
    if kept is None:
        return MentionsBook()
    try:
        return MentionsBook.model_validate_json(kept)
    except ValidationError as error:
        raise StoreError("the settings of your posts could not be read", {"errors": error.error_count()}) from error


async def read_book(store: Store) -> MentionsBook:
    return _read(await store.kv_get(MENTIONS_KEY))


async def change_book(store: Store, change: Callable[[MentionsBook], MentionsBook]) -> MentionsBook:
    """The book after ``change`` made of it, read and written in one write that no other interleaves."""
    return _read(await store.kv_update(MENTIONS_KEY, lambda kept: change(_read(kept)).model_dump_json()))


def with_settings(book: MentionsBook, settings: MentionSettings, now: float) -> MentionsBook:
    """``book`` with the owner's new settings, made at ``now``: a platform whose handle changed looks afresh (what it
    handled was another account's); when the switch was turned on or the trigger changed, every platform makes its first
    look again at once. That look takes as handled a post made before ``now`` (written while it was off, or one that
    holds the new trigger) and runs one made after it, so a post written before the first look succeeds is not lost."""
    changed: MentionsBook = book.model_copy(update={"settings": settings})
    for platform in PLATFORMS:
        state: PlatformState = state_of(book, platform)
        handle: str = handle_of(settings, platform)
        if handle != state.handle:
            changed = with_state(changed, platform, PlatformState(handle=handle, since=now))
        elif (settings.enabled and not book.settings.enabled) or settings.trigger != book.settings.trigger:
            changed = with_state(
                changed, platform, state.model_copy(update={"primed": False, "next_look_at": 0.0, "since": now})
            )
    return changed


def with_picked(book: MentionsBook, picked: Picked) -> MentionsBook:
    """``book`` with ``picked`` recorded, or the record of the same post replaced (its run told), the newest
    :data:`PICKED_KEPT` kept."""
    others: tuple[Picked, ...] = tuple(
        one for one in book.picked if (one.platform, one.post_id) != (picked.platform, picked.post_id)
    )
    return book.model_copy(update={"picked": (*others, picked)[-PICKED_KEPT:]})
