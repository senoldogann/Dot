"""The looks at the owner's own posts (item 2144): every few minutes, while the owner has switched it on, Dot reads
their own profile pages on X and LinkedIn in its browser, where they are signed in (no paid API, no model), and a post
of theirs that holds the trigger and was not handled before becomes a message in the chat "From X" or "From LinkedIn".

Why the profile and not the notifications: a post the owner writes is not among their own notifications (X and LinkedIn
notify the account mentioned, not the one writing), while their profile's Posts and Replies (X) and recent activity,
posts and comments (LinkedIn), list exactly what they wrote, beside what others wrote that the page shows around it (the
post answered, a repost), which :func:`~dotagent.proactive.mentions.owners_mentions` leaves out.

A look is :func:`look_platform`. The first look for a handle takes as handled what the owner wrote before they switched
it on (or changed the handle or the trigger): an old post is never run, and one written after it runs, even when the
first looks that succeed come later. A page is read once the posts it lists are drawn (X and LinkedIn fetch them with
scripts seconds after the page parsed). A post is written down as handled before its message is posted, so a look cut
halfway, a restart or a Check now beside the loop never runs one twice. The message is the owner's, posted as the
iMessage channel posts theirs: it starts a run in the chat when none works there, else waits in its queue, with the
choices the chat keeps. Nothing looks, and nothing is posted, while the emergency stop is engaged. A look that fails
says why on the page (signed out, a page Dot cannot read) and is tried again at the next turn; it is never taken as
"nothing new"."""

import asyncio
import contextlib
import functools
import time
from collections.abc import Awaitable, Callable
from urllib.parse import quote, urlsplit

from dotagent.agent.manager import RunManager, message_words
from dotagent.agent.mode_words import resolve_mode_with_reason
from dotagent.browser.session import PageReady, RenderedDocument
from dotagent.channels.router import DEFAULT_CHOICES
from dotagent.core.errors import DotError, NotFoundError, RunConflict
from dotagent.core.logs import get_logger
from dotagent.core.paths import failsafe_path
from dotagent.core.types import FrozenModel
from dotagent.proactive import MENTION_SOURCE
from dotagent.proactive.mention_pages import READY_SELECTORS, Platform, Post, linkedin_posts, x_posts
from dotagent.proactive.mentions import (
    CHAT_TITLES,
    MENTIONS_CHAT_KEY,
    PLATFORM_NAMES,
    PLATFORMS,
    LookEnd,
    MentionsBook,
    Picked,
    PlatformState,
    change_book,
    first_look,
    handle_of,
    kept_seen,
    owners_mentions,
    read_book,
    state_of,
    task_words,
    with_picked,
    with_state,
)
from dotagent.runtime import Runtime
from dotagent.store.models import NO_PICKS, WORKING_STATUSES, ChatChoices, RunRecord, ThreadRecord

log = get_logger(__name__)

# How often the loop sees whether a platform is due.
TICK_S: float = 30.0
# How long a page read waits for its posts to be drawn (:data:`READY_SELECTORS`) after it settled.
READY_WAIT_MS: int = 15_000
# The paths a platform sends a reader who is not signed in to. X's onboarding (``/i/jf/onboarding/web?...&mode=login``)
# is where a signed-out profile page lands now (seen 2026-11-29).
_SIGN_IN_PATHS: dict[Platform, tuple[str, ...]] = {
    "x": ("/i/flow/login", "/login", "/i/flow/signup", "/i/jf/onboarding"),
    "linkedin": ("/login", "/authwall", "/checkpoint", "/uas/login", "/signup"),
}
_LOCKS: dict[Platform, asyncio.Lock] = {}

# Reads a page in Dot's browser, where the owner is signed in, once an element the selector matches is drawn (or its
# wait ended): the address it ended on, its status and its HTML.
type PageReader = Callable[[str, str], Awaitable[RenderedDocument]]


class MentionLookError(DotError):
    """A look at a platform that came to nothing it can trust: signed out, a page that failed, one Dot cannot read."""


class LookOutcome(FrozenModel):
    """What a look came to: how it ended, the posts the pages showed, the owner's posts with the trigger, and how many
    of those were new and posted (``error`` why it failed)."""

    platform: Platform
    end: LookEnd
    posts: int
    mentions: int
    posted: int
    error: str | None


def pages_of(platform: Platform, handle: str) -> tuple[str, ...]:
    """The pages that list what the owner wrote: X's Posts and Replies; LinkedIn's posts and comments."""
    if platform == "x":
        return (f"https://x.com/{handle}/with_replies",)
    base: str = f"https://www.linkedin.com/in/{quote(handle, safe='')}/recent-activity"
    return (f"{base}/all/", f"{base}/comments/")


def signed_out(platform: Platform, landed: str) -> bool:
    """Whether the page ended on the platform's sign-in or wall."""
    path: str = urlsplit(landed).path
    return any(path.startswith(prefix) for prefix in _SIGN_IN_PATHS[platform])


def posts_of(platform: Platform, page: RenderedDocument) -> tuple[Post, ...]:
    """The posts of a page read, or a :class:`MentionLookError` that says why it cannot be trusted."""
    name: str = PLATFORM_NAMES[platform]
    if signed_out(platform, page.url):
        raise MentionLookError(
            f"Dot's browser is not signed in to {name}: sign in there (Settings › Browser), then check again",
            {"platform": platform},
        )
    if page.status >= 400:
        raise MentionLookError(
            f"{name} answered {page.status} for your profile page", {"platform": platform, "status": page.status}
        )
    return x_posts(page.html) if platform == "x" else linkedin_posts(page.html)


def browser_reader(runtime: Runtime) -> PageReader:
    """Pages read in a scratch tab of Dot's main browser session, which holds the owner's sign-ins; the owner's own
    sites, so no rule of the web tools about public addresses applies."""

    async def read(url: str, ready: str) -> RenderedDocument:
        return await runtime.browsers.main.read_page_ready(url, PageReady(ready, READY_WAIT_MS), public_only=False)

    return read


async def emergency_stop_engaged() -> bool:
    return await asyncio.to_thread(failsafe_path().exists)


async def _chat(runtime: Runtime, platform: Platform) -> ThreadRecord:
    """The chat of ``platform``'s posts, made with the first, and again when the owner deleted it."""
    key: str = f"{MENTIONS_CHAT_KEY}{platform}"
    stored: str | None = await runtime.store.kv_get(key)
    if stored is not None:
        try:
            return await runtime.store.get_thread(stored)
        except NotFoundError:
            log.info("mention_chat_made_again", platform=platform)
    thread: ThreadRecord = await runtime.store.create_thread(CHAT_TITLES[platform], MENTION_SOURCE)
    await runtime.store.set_chat_choices(thread.id, DEFAULT_CHOICES)
    await runtime.store.kv_set(key, thread.id)
    return thread


async def post_task(runtime: Runtime, manager: RunManager, platform: Platform, text: str) -> tuple[str, str | None]:
    """Post the owner's words into ``platform``'s chat as the iMessage channel posts theirs: a run when none works
    there, else a message in its queue. Returns the chat's id and the run's (None when queued). Refused
    (:class:`RunConflict`) while the emergency stop is engaged."""
    if await emergency_stop_engaged():
        raise RunConflict("nothing starts while the emergency stop is engaged", {"platform": platform})
    thread: ThreadRecord = await _chat(runtime, platform)
    newest: list[RunRecord] = await runtime.store.list_runs(1, thread.id)
    working: bool = bool(newest) and newest[0].status in WORKING_STATUSES
    choices: ChatChoices = await runtime.store.chat_choices(thread.id) or DEFAULT_CHOICES
    # The run's queued event keeps what was asked and why it gave this mode (item 2579).
    mode, mode_audit = resolve_mode_with_reason(choices.mode, text)
    goal_mode: bool | None = None if mode == "chat" else choices.goal_mode
    if not working:
        try:
            run: RunRecord = await manager.start_picked(
                text,
                mode,
                choices.model,
                thread.id,
                MENTION_SOURCE,
                None,
                choices.effort,
                choices.speed,
                None,
                choices.approvals,
                goal_mode,
                (),
                NO_PICKS,
                owner_words=message_words(text, MENTION_SOURCE),
                mode_audit=mode_audit,
            )
        except RunConflict:
            log.info("mention_queued_after_a_race", platform=platform)
        else:
            if await emergency_stop_engaged():
                # The stop came while the run was being started: it ends as one, and the post is said to have
                # started nothing.
                manager.end_by_emergency_stop(run.id)
                raise RunConflict(
                    "the emergency stop was engaged as the run started, so it was ended", {"run_id": run.id}
                )
            return thread.id, run.id
    await manager.queue(
        thread.id,
        text,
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
        MENTION_SOURCE,
        mode_audit=mode_audit,
    )
    return thread.id, None


async def _read_posts(platform: Platform, handle: str, read: PageReader) -> tuple[Post, ...]:
    found: list[Post] = []
    for url in pages_of(platform, handle):
        page: RenderedDocument = await read(url, READY_SELECTORS[platform])
        posts: tuple[Post, ...] = posts_of(platform, page)
        if not posts:
            # Where the page ended and how much it held, so that a page that shows none can be told apart from one
            # whose markup changed; none of its words.
            log.info(
                "mention_page_without_posts", platform=platform, landed=urlsplit(page.url).path, chars=len(page.html)
            )
        found.extend(posts)
    return tuple(found)


async def _write_state(runtime: Runtime, platform: Platform, change: Callable[[PlatformState], PlatformState]) -> None:
    await change_book(runtime.store, lambda book: with_state(book, platform, change(state_of(book, platform))))


def _recorded(done: Picked, book: MentionsBook) -> MentionsBook:
    return with_picked(book, done)


async def _claim(runtime: Runtime, platform: Platform, post: Post, now: float) -> bool:
    """Write ``post`` down as handled and taken, unless it was already: True when this look took it."""
    claimed: list[bool] = []

    def claim(book: MentionsBook) -> MentionsBook:
        state: PlatformState = state_of(book, platform)
        if post.id in state.seen:
            return book
        claimed.append(True)
        taken: Picked = Picked(
            platform=platform,
            post_id=post.id,
            url=post.url,
            text=post.text,
            at=now,
            thread_id=None,
            run_id=None,
            error=None,
        )
        marked: MentionsBook = with_state(
            book, platform, state.model_copy(update={"seen": kept_seen(state.seen, [post.id])})
        )
        return with_picked(marked, taken)

    await change_book(runtime.store, claim)
    return bool(claimed)


async def _look(runtime: Runtime, manager: RunManager, platform: Platform, now: float, read: PageReader) -> LookOutcome:
    book: MentionsBook = await read_book(runtime.store)
    handle: str = handle_of(book.settings, platform)
    trigger: str = book.settings.trigger
    next_look: float = now + book.settings.minutes * 60.0
    try:
        posts: tuple[Post, ...] = await _read_posts(platform, handle, read)
    except DotError as error:
        failed: str = error.message
        log.warning("mention_look_failed", platform=platform, error=error.message, context=error.context)
        await _write_state(
            runtime,
            platform,
            lambda state: state.model_copy(
                update={"looked_at": now, "next_look_at": next_look, "error": failed, "error_at": now}
            ),
        )
        return LookOutcome(platform=platform, end="failed", posts=0, mentions=0, posted=0, error=failed)
    mentions: tuple[Post, ...] = owners_mentions(posts, platform, handle, trigger)
    state: PlatformState = state_of(book, platform)
    if (not state.primed or state.handle != handle) and not posts:
        # A first look that read no post may have caught the page still loading: priming on it would run every old post
        # the next look sees. It is a failed look, made again at the next turn.
        empty: str = "the page showed no posts yet: the first look is made again at the next turn"
        log.warning("mention_first_look_empty", platform=platform)
        await _write_state(
            runtime,
            platform,
            lambda kept: kept.model_copy(
                update={"looked_at": now, "next_look_at": next_look, "error": empty, "error_at": now}
            ),
        )
        return LookOutcome(platform=platform, end="failed", posts=0, mentions=0, posted=0, error=empty)
    first: bool = not state.primed or state.handle != handle
    left: int = 0
    if first:
        # The first look for this handle: what the owner wrote before they switched it on is taken as handled, and
        # nothing old is run; what they wrote after it runs below.
        old, fresh = first_look(mentions, state.since if state.handle == handle else None, now)
        primed: dict[str, str | bool | tuple[str, ...]] = {
            "handle": handle,
            "primed": True,
            "seen": kept_seen((), [post.id for post in old]),
        }
        await _write_state(runtime, platform, lambda kept: kept.model_copy(update=primed))
        state = state.model_copy(update=primed)
        left = len(old)
        log.info("mention_primed", platform=platform, posts=len(posts), mentions=len(mentions), fresh=len(fresh))
    posted: int = 0
    for post in mentions:
        if post.id in state.seen:
            continue
        if await emergency_stop_engaged():
            break
        if not await _claim(runtime, platform, post, now):
            continue
        thread_id: str | None = None
        run_id: str | None = None
        failure: str | None = None
        try:
            thread_id, run_id = await post_task(runtime, manager, platform, task_words(post))
            posted += 1
        except DotError as error:
            failure = error.message
            log.error("mention_not_posted", platform=platform, post_id=post.id, error=error.message)
        log.info("mention_taken", platform=platform, post_id=post.id, run_id=run_id, thread_id=thread_id)
        done: Picked = Picked(
            platform=platform,
            post_id=post.id,
            url=post.url,
            text=post.text,
            at=now,
            thread_id=thread_id,
            run_id=run_id,
            error=failure,
        )
        await change_book(runtime.store, functools.partial(_recorded, done))
    await _write_state(
        runtime,
        platform,
        lambda kept: kept.model_copy(
            update={
                "looked_at": now,
                "next_look_at": next_look,
                "error": None,
                "error_at": None,
                "last": (
                    f"first look: {len(posts)} posts read; {left} of yours with {trigger} from before "
                    f"you switched it on are left as they are, {posted} newer started"
                    if first
                    else f"{len(posts)} posts read; {posted} new with {trigger}"
                ),
            }
        ),
    )
    return LookOutcome(
        platform=platform,
        end="primed" if first else "looked",
        posts=len(posts),
        mentions=len(mentions),
        posted=posted,
        error=None,
    )


async def look_platform(
    runtime: Runtime, manager: RunManager, platform: Platform, now: float, read: PageReader
) -> LookOutcome:
    """One look at ``platform``, one at a time for each (the loop and a Check now take turns)."""
    async with _LOCKS.setdefault(platform, asyncio.Lock()):
        return await _look(runtime, manager, platform, now, read)


async def look_due(runtime: Runtime, manager: RunManager, now: float, read: PageReader) -> int:
    """Look at each platform that is switched on, has a handle and is due at ``now``. Nothing looks while the emergency
    stop is engaged. Returns how many looked."""
    if await emergency_stop_engaged():
        return 0
    book: MentionsBook = await read_book(runtime.store)
    if not book.settings.enabled:
        return 0
    looked: int = 0
    for platform in PLATFORMS:
        if handle_of(book.settings, platform) == "" or state_of(book, platform).next_look_at > now:
            continue
        await look_platform(runtime, manager, platform, now, read)
        looked += 1
    return looked


async def check_now(runtime: Runtime, manager: RunManager, read: PageReader) -> tuple[LookOutcome, ...]:
    """The owner's Check now: a look at each platform with a handle, at once. Refused (:class:`RunConflict`) while it
    is switched off and while the emergency stop is engaged."""
    book: MentionsBook = await read_book(runtime.store)
    if not book.settings.enabled:
        raise RunConflict("switch on Your posts first", {})
    if await emergency_stop_engaged():
        raise RunConflict("nothing looks while the emergency stop is engaged", {})
    now: float = time.time()
    return tuple(
        [
            await look_platform(runtime, manager, platform, now, read)
            for platform in PLATFORMS
            if handle_of(book.settings, platform) != ""
        ]
    )


async def mention_loop(runtime: Runtime, manager: RunManager, stopping: asyncio.Event) -> None:
    """Until the daemon starts to stop, every :data:`TICK_S` look at the platforms that are due. A tick that fails is
    logged, and the next one goes on."""
    read: PageReader = browser_reader(runtime)
    while not stopping.is_set():
        try:
            await look_due(runtime, manager, time.time(), read)
        except DotError as error:
            log.error("mentions_tick_failed", error=error.message, context=error.context)
        except Exception:
            log.exception("mentions_tick_crashed")
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stopping.wait(), TICK_S)
