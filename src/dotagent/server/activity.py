"""Activity: everything in motion in one list (item 47). Five sections, read from the live runs, the approvals, the
schedules, the campaigns and the notes: what waits for the user, what works now, what ended today, what was learned
today (the journal and the lessons, item 72) and what is due later today. The sidebar shows the first two above the
chats; the home's Today strip shows all five."""

import time
from collections.abc import Mapping
from datetime import datetime

from dotagent.agent.lessons import LESSON_TAG
from dotagent.agent.manager import RunManager
from dotagent.agent.reflection import last_reflection, reflection_failure
from dotagent.agent.reflection_record import Reflection, ReflectionFailure, summary_line
from dotagent.memory.service import JOURNAL_TAG
from dotagent.notify.needs_you import open_asks
from dotagent.server.views import ActivityCount, ActivityRow, ActivityView
from dotagent.store.db import Store
from dotagent.store.models import (
    ApprovalRecord,
    CampaignRecord,
    MemoryRecord,
    RunRecord,
    ScheduleRecord,
)

# How many of the newest runs are read for the ones that ended today.
_RECENT_RUNS: int = 60
_TITLE_CHARS: int = 120
_ENDED: frozenset[str] = frozenset({"done", "failed", "cancelled"})
# How many lesson notes are read for the ones written today, and how many journal notes for today's.
_LESSONS_READ: int = 50
_JOURNALS_READ: int = 3


def _title(text: str) -> str:
    first: str = text.strip().splitlines()[0] if text.strip() else "Untitled"
    return first if len(first) <= _TITLE_CHARS else f"{first[: _TITLE_CHARS - 1]}…"


def start_of_today(now: float) -> float:
    today: datetime = datetime.fromtimestamp(now).astimezone()
    return today.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def _end_of_today(now: float) -> float:
    return start_of_today(now) + 86400.0


def _clock(moment: float) -> str:
    """``14:30``, in this Mac's zone, as the day's rows say when something is due."""
    return datetime.fromtimestamp(moment).astimezone().strftime("%H:%M")


def _approval_row(approval: ApprovalRecord, run: RunRecord, kind: str, detail: str) -> ActivityRow:
    return ActivityRow(
        id=approval.id,
        section="waiting",
        kind=kind,
        title=_title(approval.summary),
        detail=detail,
        channel="",
        since=approval.created_at,
        href=f"#/runs/{run.id}",
        run_id=run.id,
        status=run.status,
        minutes=None,
        tokens=None,
        steps=None,
        parent_run_id=None,
        actor_id=None,
        thread_id=run.thread_id,
    )


def _actor_of(run: RunRecord) -> str | None:
    """Whose face the row wears: the agent's for a run of an agent (item 86), the campaign's for a session, a delegated
    run's own, none for a run of Dot's own."""
    if run.agent_id is not None:
        return run.agent_id
    if run.campaign_id is not None:
        return run.campaign_id
    return run.id if run.parent_run_id is not None else None


async def _root_thread(store: Store, run: RunRecord) -> str | None:
    """The chat of the run at the top of ``run``'s delegations (item 1074), None for a run no other run started."""
    if run.parent_run_id is None:
        return None
    top: RunRecord = run
    while top.parent_run_id is not None:
        top = await store.get_run(top.parent_run_id)
    return top.thread_id


async def _run_row(
    store: Store, channels: Mapping[str, str], run: RunRecord, section: str, kind: str, detail: str, title: str
) -> ActivityRow:
    """A row for a run; one that ended carries its minutes and its tokens. ``channels``: the channel of each run's last
    tool result (:meth:`Store.last_result_channels`), read for every row at once."""
    return ActivityRow(
        id=run.id,
        section=section,
        kind=kind,
        title=title,
        detail=detail,
        channel=channels.get(run.id, ""),
        since=run.created_at if run.finished_at is None else run.finished_at,
        href=f"#/runs/{run.id}",
        run_id=run.id,
        status=run.status,
        minutes=None if run.finished_at is None else (run.finished_at - run.created_at) / 60,
        tokens=None if run.finished_at is None else run.input_tokens + run.output_tokens,
        steps=run.steps,
        parent_run_id=run.parent_run_id,
        actor_id=_actor_of(run),
        root_thread_id=await _root_thread(store, run),
        thread_id=run.thread_id,
    )


async def _working_row(store: Store, channels: Mapping[str, str], run: RunRecord) -> ActivityRow:
    """A run that works now: a session of a campaign, a run delegated by another, or a run of its own."""
    if run.campaign_id is not None:
        campaign: CampaignRecord = await store.get_campaign(run.campaign_id)
        return await _run_row(
            store, channels, run, "working", "campaign", "a session of the campaign", _title(campaign.title)
        )
    if run.parent_run_id is not None:
        return await _run_row(
            store, channels, run, "working", "delegated", "a helper of another task", _title(run.goal)
        )
    return await _run_row(store, channels, run, "working", "run", "", _title(run.goal))


def _note_row(note: MemoryRecord, kind: str) -> ActivityRow:
    """A lesson or the journal written today: a lesson opens the run it came from, the journal the Memory page."""
    return ActivityRow(
        id=note.id,
        section="learned",
        kind=kind,
        title=_title(note.content),
        detail="",
        channel="",
        since=note.created_at,
        href=f"#/runs/{note.source_run}" if kind == "lesson" and note.source_run is not None else "#/memory",
        run_id=None,
        status="",
        minutes=None,
        tokens=None,
        steps=None,
        parent_run_id=None,
        actor_id=None,
    )


def _due_schedule_row(schedule: ScheduleRecord, due: float) -> ActivityRow:
    return ActivityRow(
        id=f"due-{schedule.id}",
        section="due",
        kind="schedule",
        title=_title(schedule.name),
        detail=f"fires at {_clock(due)}",
        channel="",
        since=due,
        href="#/settings/schedules",
        run_id=None,
        status="scheduled",
        minutes=None,
        tokens=None,
        steps=None,
        parent_run_id=None,
        actor_id=schedule.id,
        thread_id=schedule.thread_id,
    )


def _due_campaign_row(campaign: CampaignRecord, due: float) -> ActivityRow:
    return ActivityRow(
        id=f"due-{campaign.id}",
        section="due",
        kind="campaign",
        title=_title(campaign.title),
        detail=f"next session at {_clock(due)}",
        channel="",
        since=due,
        href=f"#/campaigns/{campaign.id}",
        run_id=None,
        status="scheduled",
        minutes=None,
        tokens=None,
        steps=None,
        parent_run_id=None,
        actor_id=campaign.id,
    )


async def _learned_today(store: Store, today: float) -> list[ActivityRow]:
    """The journal note and the lessons written today, newest first."""
    rows: list[ActivityRow] = [
        _note_row(note, "journal")
        for note in await store.memories_with_tag(JOURNAL_TAG, _JOURNALS_READ)
        if note.created_at >= today
    ]
    rows.extend(
        _note_row(note, "lesson")
        for note in await store.memories_with_tag(LESSON_TAG, _LESSONS_READ)
        if note.created_at >= today
    )
    rows.sort(key=lambda row: row.since, reverse=True)
    return rows


async def _due_today(store: Store, now: float) -> list[ActivityRow]:
    """The schedules that fire and the campaigns whose next session starts before the day ends, soonest first."""
    end: float = _end_of_today(now)
    rows: list[ActivityRow] = [
        _due_schedule_row(schedule, schedule.next_run_at)
        for schedule in await store.list_schedules()
        if schedule.enabled and schedule.next_run_at is not None and schedule.next_run_at <= end
    ]
    rows.extend(
        _due_campaign_row(campaign, campaign.next_session_at)
        for campaign in await store.list_campaigns()
        if campaign.status == "active" and campaign.next_session_at is not None and campaign.next_session_at <= end
    )
    rows.sort(key=lambda row: row.since)
    return rows


def _reflection_row(reflection: Reflection) -> ActivityRow:
    """The reflection that ran today, among what ended: it opens the Memory page, where its journal and lessons are."""
    return ActivityRow(
        id="reflection",
        section="recent",
        kind="reflection",
        title=summary_line(reflection),
        detail="the nightly review of the day's runs",
        channel="",
        since=reflection.at,
        href="#/memory",
        run_id=None,
        status="done",
        minutes=None,
        tokens=None,
        steps=None,
        parent_run_id=None,
        actor_id=None,
    )


def _reflection_failed_row(failure: ReflectionFailure) -> ActivityRow:
    """The reflection that failed today, among what ended: it says what failed and opens the Memory page."""
    return ActivityRow(
        id="reflection",
        section="recent",
        kind="reflection",
        title=f"The nightly review failed: {failure.error}",
        detail="it is tried again at its next time; dotx reflect runs it now",
        channel="",
        since=failure.at,
        href="#/memory",
        run_id=None,
        status="failed",
        minutes=None,
        tokens=None,
        steps=None,
        parent_run_id=None,
        actor_id=None,
    )


async def live_runs(store: Store, manager: RunManager) -> dict[str, RunRecord]:
    """The runs at work here, by id: this daemon's and, where it relays them, those of the ``dotx`` commands that work
    on the pages as its own do, whose questions answered here reach the command."""
    live: dict[str, RunRecord] = {}
    for run_id in [*manager.active_run_ids(), *manager.elsewhere_run_ids()]:
        live[run_id] = await store.get_run(run_id)
    return live


async def activity_view(store: Store, manager: RunManager, now: float) -> ActivityView:
    """The three sections at ``now``: waiting (the approvals and questions runs wait for, the questions runs left for
    the user, the runs the user holds),
    working (the live runs that wait for nothing: a schedule about to fire is no work yet, and is under due, item 608),
    ended_delegated (the runs that
    the runs of working delegated and that have ended, oldest first), recent (the runs that ended today but those,
    and the reflection that ran today, newest first), learned_today (the journal and the lessons written today) and
    due (the schedules and campaign sessions due before the day ends)."""
    waiting: list[ActivityRow] = []
    working: list[ActivityRow] = []
    live: dict[str, RunRecord] = await live_runs(store, manager)
    covered: set[str] = set()
    for ask, asking in await open_asks(store, live):
        if ask.status == "pending":
            kind: str = "question" if ask.severity == "question" else "approval"
            waiting.append(_approval_row(ask, asking, kind, "waits for your answer"))
            covered.add(asking.id)
        elif ask.kept_until is not None:
            # A step handed to the owner, or a question for their yes, that nobody answered in time (items 482, 483).
            detail: str = (
                "kept for you; once you did it, saying so carries the work on"
                if ask.severity == "handoff"
                else "kept for you; allowing it once carries the work on"
            )
            waiting.append(_approval_row(ask, asking, "approval", detail))
        else:
            waiting.append(_approval_row(ask, asking, "question", "left for you; answering carries the work on"))
    # The runs the rows are of, read first, so that their channels are read in one query (item 2199): a query
    # and a whole tool result decoded for each of 60 rows made the Activity view the slowest read a page opens with.
    # A run at work shows every run it delegated (item 198): those that ended stay under it, until it ends too.
    children: list[RunRecord] = []
    for run in live.values():
        if run.id in covered or run.parent_run_id is not None or manager.held(run.id):
            continue
        children.extend(
            child for child in await store.list_child_runs(run.id) if child.id not in live and child.status in _ENDED
        )
    under: set[str] = {child.id for child in children}
    today: float = start_of_today(now)
    ended_today: list[RunRecord] = [
        run
        for run in await store.list_runs(_RECENT_RUNS, None)
        if run.status in _ENDED and run.finished_at is not None and run.finished_at >= today and run.id not in under
    ]
    channels: dict[str, str] = await store.last_result_channels(
        [*live, *(child.id for child in children), *(run.id for run in ended_today)]
    )
    for run in live.values():
        if manager.held(run.id):
            waiting.append(
                await _run_row(store, channels, run, "waiting", "takeover", "you have its browser", _title(run.goal))
            )
            covered.add(run.id)
    for run in live.values():
        if run.id not in covered:
            working.append(await _working_row(store, channels, run))
    ended_delegated: list[ActivityRow] = [await _working_row(store, channels, child) for child in children]
    recent: list[ActivityRow] = [
        await _run_row(store, channels, run, "recent", "run", "", _title(run.goal)) for run in ended_today
    ]
    reflection: Reflection | None = await last_reflection(store)
    failed: ReflectionFailure | None = await reflection_failure(store)
    if failed is not None and failed.at >= today:
        recent.append(_reflection_failed_row(failed))
    elif reflection is not None and reflection.at >= today:
        recent.append(_reflection_row(reflection))
    waiting.sort(key=lambda row: row.since)
    working.sort(key=lambda row: row.since)
    recent.sort(key=lambda row: row.since, reverse=True)
    return ActivityView(
        waiting=waiting,
        working=working,
        ended_delegated=ended_delegated,
        recent=recent,
        learned_today=await _learned_today(store, today),
        due=await _due_today(store, now),
        generated_at=now,
    )


async def current_activity(store: Store, manager: RunManager) -> ActivityView:
    return await activity_view(store, manager, time.time())


async def activity_count(store: Store, manager: RunManager) -> ActivityCount:
    """How many rows the waiting and the working sections of :func:`activity_view` hold, and the state they add up to,
    read from the live runs and the open asks alone (item 2172). The desktop shell asks it every second with an 800 ms
    limit; built from the whole view it read the latest tool result of each of the 60 newest runs too, 160 to 490 ms of
    the one connection on the owner's database and seconds while other work held it, and ten slow answers in a row
    showed the "Dot is not running" page over a daemon that was running."""
    live: dict[str, RunRecord] = await live_runs(store, manager)
    asks: list[tuple[ApprovalRecord, RunRecord]] = await open_asks(store, live)
    held: set[str] = {run_id for run_id in live if manager.held(run_id)}
    covered: set[str] = held | {asking.id for ask, asking in asks if ask.status == "pending"}
    waiting: int = len(asks) + len(held)
    working: int = sum(1 for run_id in live if run_id not in covered)
    return ActivityCount(
        waiting=waiting, working=working, state="waiting" if waiting else "working" if working else "idle"
    )
