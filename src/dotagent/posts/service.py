"""The owner's Share and Discard on a post card (item 2356): the press is kept as a row (the insert is the claim), a
share waits for its time on its platform, and its run is started, followed to its end and settled here.

What only the store and the share run's tools may do is theirs: the row's every move is a compare-and-set
(``Store.move_post_share`` and its siblings), and ``post_shared`` alone marks a share shared."""

import asyncio
import contextlib
import secrets
import time

from pydantic import ValidationError

from dotagent.agent.manager import RunManager, stricter_approvals
from dotagent.config_edit import set_post_account
from dotagent.core.errors import DotError, InvalidValueError, NotFoundError, RunConflict
from dotagent.core.ids import new_id
from dotagent.core.logs import get_logger
from dotagent.core.paths import config_path
from dotagent.core.text import truncate_tail
from dotagent.policy.types import ApprovalMode
from dotagent.posts.shares import (
    MAY_HAVE_POSTED,
    PLATFORMS,
    POST_DRAFT_SETTLED_EVENT,
    QUEUED_FOR_AT_MOST_S,
    STOPPED_WHILE_SHARING,
    accounts_by_platform,
    draft_again_data,
    hidden_characters,
    next_due,
    settled_data,
    share_goal,
    share_opening,
)
from dotagent.runtime import Runtime
from dotagent.store.models import EventRecord, PostPlatform, PostShareRecord, RunRecord
from dotagent.tools.cards import CARDS_EVENT, CardsShown, Post, StoredImage

log = get_logger(__name__)
# How long a share whose chat was busy waits before it is tried again.
BUSY_RETRY_S: float = 30.0
# The longest the loop sleeps without looking again (a share a day old goes back to the draft).
_LONGEST_SLEEP_S: float = 3_600.0
_RESULT_CHARS: int = 400


def accounts_of(runtime: Runtime) -> dict[PostPlatform, str]:
    """The owner's handle on each platform, as the config holds them."""
    return accounts_by_platform(runtime.config.posts.accounts)


def _shared_card(event: EventRecord, card_index: int) -> Post[str, StoredImage]:
    """The ``card_index``-th card of a stored ``cards_shown`` event, when it is a post card's draft; anything else is
    refused, as a card that has no Share."""
    if event.kind != CARDS_EVENT:
        raise InvalidValueError("the event is not a card's", {"event_id": event.id, "kind": event.kind})
    try:
        shown: CardsShown = CardsShown.model_validate(event.data)
    except ValidationError as exc:
        raise InvalidValueError("the stored cards cannot be read", {"event_id": event.id, "error": str(exc)}) from exc
    if not 0 <= card_index < len(shown.cards):
        raise InvalidValueError("the event has no such card", {"event_id": event.id, "card_index": card_index})
    card = shown.cards[card_index]
    if not isinstance(card, Post) or card.state != "draft":
        raise InvalidValueError("only a post card's draft is shared", {"event_id": event.id, "card_index": card_index})
    return card


def _log_loop_end(task: asyncio.Task[None]) -> None:
    """Say in the log why the loop of the shares ended, when it was not the daemon's stop: no share starts after it."""
    if task.cancelled():
        return
    error: BaseException | None = task.exception()
    if error is not None:
        log.error("post_shares_loop_ended", error=str(error), error_type=type(error).__name__, exc_info=error)


def _log_follow_end(task: asyncio.Task[None]) -> None:
    """Say in the log why following a share's run failed: its share stays sharing until the next start settles it."""
    if task.cancelled():
        return
    error: BaseException | None = task.exception()
    if error is not None:
        log.error("post_share_follow_failed", task=task.get_name(), error_type=type(error).__name__, exc_info=error)


class PostShares:
    """The shares of post cards of one daemon: the owner's presses, the loop that starts each share's run at its time,
    and the follow of each run to its end. ``accounts`` are the owner's handles, kept live as their yes writes one."""

    def __init__(self, runtime: Runtime, manager: RunManager) -> None:
        self._runtime: Runtime = runtime
        self._manager: RunManager = manager
        self._accounts: dict[PostPlatform, str] = accounts_of(runtime)
        self._wake: asyncio.Event = asyncio.Event()
        self._loop: asyncio.Task[None] | None = None
        self._follows: set[asyncio.Task[None]] = set()

    async def start(self) -> int:
        """Settle what a stopped daemon left (a share left ``sharing`` may have been posted: ``unknown``) and start
        the loop. Returns how many shares were settled."""
        settled: list[PostShareRecord] = await self._runtime.store.settle_unsettled_shares(STOPPED_WHILE_SHARING)
        for share in settled:
            await self._tell(share)
        self._loop = asyncio.create_task(self._run_loop(), name="post-shares")
        self._loop.add_done_callback(_log_loop_end)
        return len(settled)

    async def close(self) -> None:
        """Stop the loop and the follows; a share at work is settled at the next start."""
        tasks: list[asyncio.Task[None]] = [*self._follows, *([] if self._loop is None else [self._loop])]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _tell(self, share: PostShareRecord) -> None:
        await self._runtime.bus.emit(share.run_id, POST_DRAFT_SETTLED_EVENT, settled_data(share), True)

    async def _tell_draft(self, share: PostShareRecord) -> None:
        await self._runtime.bus.emit(share.run_id, POST_DRAFT_SETTLED_EVENT, draft_again_data(share), True)

    async def discard(self, run_id: str, event_id: int, card_index: int) -> PostShareRecord:
        """The owner's Discard: the card is set aside (a share that failed may be discarded too); 409 when it was
        shared, is queued or at work."""
        store = self._runtime.store
        event: EventRecord = await store.run_event(run_id, event_id)
        card: Post[str, StoredImage] = _shared_card(event, card_index)
        run: RunRecord = await store.get_run(run_id)
        now: float = time.time()
        record: PostShareRecord = PostShareRecord(
            id=new_id("shr"),
            run_id=run_id,
            event_id=event_id,
            card_index=card_index,
            thread_id=run.thread_id,
            platform=card.platform,
            handle="" if card.author is None else card.author.handle,
            text=card.text,
            reply_to_url=None if card.in_reply_to is None else card.in_reply_to.url,
            state="discarded",
            due_at=now,
            share_run_id=None,
            url=None,
            error=None,
            created_at=now,
            updated_at=now,
        )
        if await store.claim_post_share(record):
            await self._tell(record)
            return record
        found: PostShareRecord | None = await store.post_share_of_card(event_id, card_index)
        if found is None:
            raise RunConflict("the card's press changed meanwhile: try again", {"event_id": event_id})
        moved: PostShareRecord = await store.move_post_share(found.id, ("failed",), "discarded", found.error, None)
        await self._tell(moved)
        return moved

    async def share(self, run_id: str, event_id: int, card_index: int, handle: str | None) -> PostShareRecord:
        """The owner's Share: the card's words as stored, on the owner's account, queued for their time on the platform
        (at once, or ``[posts] share_spacing_minutes`` after the last). ``handle`` is the owner's yes to "Post as @…?"
        where no handle of theirs is set yet, which is written to the config. Refused (422) for a card with media, with
        characters the owner could not see, or naming another account; 409 when the card was pressed already."""
        store = self._runtime.store
        event: EventRecord = await store.run_event(run_id, event_id)
        card: Post[str, StoredImage] = _shared_card(event, card_index)
        if card.media:
            raise InvalidValueError("a post with pictures cannot be shared yet", {"event_id": event_id})
        if not PLATFORMS[card.platform].takes_text_alone:
            raise InvalidValueError(
                f"a {PLATFORMS[card.platform].name} post needs a picture, which a share cannot carry yet",
                {"platform": card.platform},
            )
        hidden: tuple[str, ...] = hidden_characters(card.text)
        if hidden:
            raise InvalidValueError(
                "the draft holds characters you cannot see, so it is not shared: ask for it again",
                {"event_id": event_id, "characters": list(hidden)},
            )
        replied: str | None = None if card.in_reply_to is None else card.in_reply_to.url
        if card.in_reply_to is not None and replied is None:
            raise InvalidValueError("a reply is shared only with the address of the post it answers", {})
        account: str = await self._account(card, handle)
        run: RunRecord = await store.get_run(run_id)
        now: float = time.time()
        spacing_s: float = self._runtime.config.posts.share_spacing_minutes * 60.0
        record: PostShareRecord = PostShareRecord(
            id=new_id("shr"),
            run_id=run_id,
            event_id=event_id,
            card_index=card_index,
            thread_id=run.thread_id,
            platform=card.platform,
            handle=account,
            text=card.text,
            reply_to_url=replied,
            state="queued",
            due_at=next_due(now, await store.last_share_due(card.platform), spacing_s),
            share_run_id=None,
            url=None,
            error=None,
            created_at=now,
            updated_at=now,
        )
        if not await store.claim_post_share(record):
            found: PostShareRecord | None = await store.post_share_of_card(event_id, card_index)
            raise RunConflict(
                f"the card was pressed already: its share is {'gone' if found is None else found.state}",
                {"event_id": event_id, "card_index": card_index},
            )
        log.info("post_share_queued", share_id=record.id, platform=record.platform, due_at=record.due_at)
        await self._tell(record)
        self._wake.set()
        return record

    async def _account(self, card: Post[str, StoredImage], asked: str | None) -> str:
        """The owner's handle the card is shared as: the one set for its platform, which the card must name if it
        names one; where none is set, the one the owner said yes to (``asked``), written to the config."""
        platform: PostPlatform = card.platform
        named: str = "" if card.author is None else card.author.handle
        kept: str = self._accounts[platform]
        if kept != "":
            if named != "" and named.casefold() != kept.casefold():
                raise InvalidValueError(
                    f"the card is @{named}'s, not your @{kept}: only your own account's posts are shared",
                    {"platform": platform, "card": named, "account": kept},
                )
            if asked is not None and asked.removeprefix("@").casefold() != kept.casefold():
                raise InvalidValueError(f"your {PLATFORMS[platform].name} account is @{kept}", {"asked": asked})
            return kept
        if asked is None:
            raise InvalidValueError(
                f"no {PLATFORMS[platform].name} account of yours is set: say which one to post as",
                {"platform": platform, "needs_handle": True, "suggested": named},
            )
        handle: str = asked.strip().removeprefix("@")
        if PLATFORMS[platform].handle.fullmatch(handle) is None:
            raise InvalidValueError(f"{handle!r} is not a {PLATFORMS[platform].name} handle", {"platform": platform})
        if named != "" and named.casefold() != handle.casefold():
            raise InvalidValueError(f"the card is @{named}'s, not @{handle}'s", {"platform": platform})
        await asyncio.to_thread(set_post_account, config_path(), platform, handle)
        self._accounts[platform] = handle
        log.info("post_account_set", platform=platform, handle=handle)
        return handle

    async def cancel(self, share_id: str) -> PostShareRecord:
        """Take a queued share back: the card is a draft again; 409 when its run started already."""
        dropped: PostShareRecord = await self._runtime.store.drop_queued_share(share_id)
        await self._tell_draft(dropped)
        self._wake.set()
        return dropped

    async def retry(self, share_id: str) -> PostShareRecord:
        """Try a failed share again: queued for its time on the platform; 409 for a share that did not fail."""
        store = self._runtime.store
        share: PostShareRecord = await store.get_post_share(share_id)
        spacing_s: float = self._runtime.config.posts.share_spacing_minutes * 60.0
        due: float = next_due(time.time(), await store.last_share_due(share.platform), spacing_s)
        moved: PostShareRecord = await store.move_post_share(share_id, ("failed",), "queued", None, due)
        await self._tell(moved)
        self._wake.set()
        return moved

    async def _run_loop(self) -> None:
        """Start each queued share at its time, and send back to the draft those a day old."""
        while True:
            self._wake.clear()
            try:
                sleep_s: float = await self._round()
            except DotError as exc:
                # A store that refused one round is tried again a moment later: the shares wait, none is lost.
                log.error("post_shares_round_failed", error=exc.message, context=exc.context)
                sleep_s = BUSY_RETRY_S
            except Exception:
                # Any other failure of a round (a stored row that does not read) is logged and tried again too: the
                # loop ending would leave every queued share waiting until the daemon starts again.
                log.exception("post_shares_round_failed")
                sleep_s = BUSY_RETRY_S
            # The wait ends at the next share's time, or at once when a press, a cancel or a retry wakes it.
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), timeout=max(sleep_s, 0.05))

    async def _round(self) -> float:
        """One look: the shares a day old go back to the draft, the due ones start. Returns how long to sleep."""
        store = self._runtime.store
        for old in await store.drop_queued_shares(time.time() - QUEUED_FOR_AT_MOST_S):
            log.info("post_share_expired", share_id=old.id)
            await self._tell_draft(old)
        queued: list[PostShareRecord] = await store.post_shares_in("queued")
        now: float = time.time()
        busy: bool = False
        for share in queued:
            if share.due_at <= now:
                busy = not await self._begin(share) or busy
        later: list[float] = [share.due_at - now for share in queued if share.due_at > now]
        return min([_LONGEST_SLEEP_S, *later, *([BUSY_RETRY_S] if busy else [])])

    async def _begin(self, share: PostShareRecord) -> bool:
        """Start the run of a due share. Returns ``False`` when its chat was busy and it stays queued."""
        store = self._runtime.store
        try:
            claimed: PostShareRecord = await store.begin_post_share(share.id)
        except (RunConflict, NotFoundError) as exc:
            log.info("post_share_not_begun", share_id=share.id, reason=exc.message)
            return True
        await self._tell(claimed)
        try:
            card_run: RunRecord = await store.get_run(share.run_id)
            approvals: ApprovalMode = stricter_approvals(self._runtime.config.policy.approvals, card_run.approvals)
            run: RunRecord = await self._manager.start_share(
                share_goal(claimed),
                share_opening(claimed, secrets.token_hex(8)),
                claimed.thread_id,
                claimed.run_id,
                approvals,
            )
        except RunConflict as exc:
            log.info("post_share_chat_busy", share_id=share.id, thread_id=share.thread_id, reason=exc.message)
            await self._tell(await store.requeue_post_share(share.id))
            return False
        except DotError as exc:
            log.warning("post_share_not_started", share_id=share.id, error=exc.message, context=exc.context)
            failed: PostShareRecord = await store.move_post_share(
                share.id, ("sharing",), "failed", f"The share could not start: {exc.message}", None
            )
            await self._tell(failed)
            return True
        await store.set_post_share_run(share.id, run.id)
        log.info("post_share_started", share_id=share.id, share_run_id=run.id, approvals=approvals)
        follow: asyncio.Task[None] = asyncio.create_task(self._follow(share.id, run.id), name=f"share-{share.id}")
        self._follows.add(follow)
        follow.add_done_callback(self._follows.discard)
        follow.add_done_callback(_log_follow_end)
        return True

    async def _follow(self, share_id: str, share_run_id: str) -> None:
        """Settle a share once its run ended without ``post_shared``: ``unknown`` when a step of it was classified as a
        public post (it may have clicked Post), else ``failed`` with the run's own words."""
        ended: RunRecord = await self._manager.wait(share_run_id)
        store = self._runtime.store
        share: PostShareRecord = await store.get_post_share(share_id)
        if share.state != "sharing":
            return
        posted: bool = await store.run_flagged(share_run_id, "public_post")
        said: str = truncate_tail(ended.result, _RESULT_CHARS)
        error: str = MAY_HAVE_POSTED if posted else f"The share did not post it: {said or ended.status}"
        try:
            settled: PostShareRecord = await store.move_post_share(
                share_id, ("sharing",), "unknown" if posted else "failed", error, None
            )
        except RunConflict as exc:
            log.info("post_share_settled_meanwhile", share_id=share_id, reason=exc.message)
            return
        log.info("post_share_ended", share_id=share_id, state=settled.state, share_run_id=share_run_id)
        await self._tell(settled)
