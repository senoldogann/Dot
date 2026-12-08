"""The routine agenda (item 2859): the next runs of every enabled schedule over the coming week, grouped by day, from
the same computation that fires them (:func:`dotagent.scheduler.timing.firings`). Read-only: nothing here starts,
moves or switches a run.

A run is a schedule's firing time, not a promise. Each says what may stop it from starting: the watched sources it looks
at first (a firing that finds them as they were starts no run), the owner's check (it may say not to wake), and the Mac
asleep (a schedule's firing that comes while it sleeps starts late when it wakes, or not at all past
``[scheduler] catch_up_s``). Two runs of different schedules within :data:`OVERLAP_S` of each other say so on both.

Nothing here reads a store or a clock; the caller reads the records and the time."""

import bisect
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from dotagent.core.errors import ToolInputError
from dotagent.core.types import FrozenModel
from dotagent.scheduler.timing import firings
from dotagent.store.models import AgentRecord, ScheduleRecord

type AgendaCaution = Literal["watch", "check", "asleep"]

# How far ahead the agenda looks: the coming week.
DAYS: int = 7
# Two runs of different schedules this many seconds apart or fewer are flagged as overlapping: Dot works on one thing
# at a time per chat and the Mac on a few, so runs this close slow one another.
OVERLAP_S: int = 300
# The most runs listed of one schedule; one that fires more often says it has more (a schedule every five minutes has
# two thousand in a week).
MOST_RUNS: int = 48
# The most firings of one schedule a week can hold: cron's finest step is a minute.
_WEEK_FIRINGS: int = DAYS * 24 * 60
_DAY_S: int = 86_400
_OVERLAP_NAMES: int = 3


class AgendaRun(FrozenModel):
    """One run to come, as its row shows it. ``state`` is ``scheduled`` (it has not started; it is only a time).
    ``bot`` is the name of the bot it runs as, ``None`` for Dot. ``time`` is its clock time in the agenda's zone and
    ``cautions`` what may stop it from starting. ``overlaps`` names the other schedules with a run within
    :data:`OVERLAP_S` of this one."""

    schedule_id: str
    name: str
    bot: str | None
    at: float
    time: str
    state: Literal["scheduled"]
    cautions: tuple[AgendaCaution, ...]
    overlaps: tuple[str, ...]


class AgendaDay(FrozenModel):
    """The runs of one day (``date`` as ``YYYY-MM-DD`` in the agenda's zone), earliest first."""

    date: str
    runs: tuple[AgendaRun, ...]


class Agenda(FrozenModel):
    """The coming days that have runs, the earliest first. ``more`` names the schedules with more runs than
    :data:`MOST_RUNS` listed. ``held_awake`` says whether Dot keeps the Mac awake around its work (``[daemon]
    keep_awake``) and ``catch_up_s`` how late a firing missed while the Mac slept may still start."""

    zone: str
    days: tuple[AgendaDay, ...]
    more: tuple[str, ...]
    held_awake: bool
    catch_up_s: int
    overlap_s: int


class _Planned(FrozenModel):
    record: ScheduleRecord
    bot: str | None
    at: float


def _times(record: ScheduleRecord, zone: ZoneInfo, now: float, end: float) -> list[float]:
    """Every firing time of ``record`` in (``now``, ``end``]; the caller lists at most :data:`MOST_RUNS` of them."""
    if record.cron is None:
        due: bool = record.run_at is not None and now < record.run_at <= end
        return [record.run_at] if due and record.run_at is not None else []
    try:
        found: list[float] = firings(record.cron, now, zone, _WEEK_FIRINGS + 1)
    except ToolInputError:
        # A stored expression the clock cannot read has no times to show; the schedule's own page says it.
        return []
    return [moment for moment in found if moment <= end]


def _cautions(record: ScheduleRecord, held_awake: bool) -> tuple[AgendaCaution, ...]:
    found: list[AgendaCaution] = []
    if record.options.watch:
        found.append("watch")
    if record.options.precheck is not None:
        found.append("check")
    if not held_awake:
        found.append("asleep")
    return tuple(found)


def _runs_on(record: ScheduleRecord, agents: Mapping[str, AgentRecord]) -> bool:
    """Whether the schedule's runs can start: switched on, and not as a bot that is paused."""
    if not record.enabled:
        return False
    agent: AgentRecord | None = None if record.options.agent_id is None else agents.get(record.options.agent_id)
    return agent is None or agent.paused_at is None


def _overlaps(listed: Sequence[_Planned], every: Sequence[_Planned]) -> list[tuple[str, ...]]:
    """For each of ``listed``, the other schedules with a run within :data:`OVERLAP_S` of it among ``every`` run of the
    week (sorted by time), the runs past a schedule's :data:`MOST_RUNS` included."""
    moments: list[float] = [item.at for item in every]
    found: list[tuple[str, ...]] = []
    for item in listed:
        low: int = bisect.bisect_left(moments, item.at - OVERLAP_S)
        high: int = bisect.bisect_right(moments, item.at + OVERLAP_S)
        names: list[str] = []
        for other in every[low:high]:
            if other.record.id != item.record.id and other.record.name not in names:
                names.append(other.record.name)
        found.append(tuple(names[:_OVERLAP_NAMES]))
    return found


def agenda(
    schedules: Sequence[ScheduleRecord],
    agents: Sequence[AgentRecord],
    zones: Mapping[str, ZoneInfo],
    zone: ZoneInfo,
    now: float,
    held_awake: bool,
    catch_up_s: int,
) -> Agenda:
    """The runs of the enabled ``schedules`` in the :data:`DAYS` days after ``now``, grouped by the day they fall on in
    ``zone``. ``zones`` gives the zone each schedule's own times are read in (by its id; ``zone`` for one it does not
    name). A schedule that is off, or runs as a paused bot, has none."""
    by_agent: dict[str, AgentRecord] = {agent.id: agent for agent in agents}
    end: float = now + DAYS * _DAY_S
    planned: list[_Planned] = []
    every: list[_Planned] = []
    more: list[str] = []
    for record in schedules:
        if not _runs_on(record, by_agent):
            continue
        moments: list[float] = _times(record, zones.get(record.id, zone), now, end)
        if len(moments) > MOST_RUNS:
            more.append(record.name)
        agent: AgentRecord | None = None if record.options.agent_id is None else by_agent.get(record.options.agent_id)
        bot: str | None = None if agent is None else agent.name
        runs_of: list[_Planned] = [_Planned(record=record, bot=bot, at=moment) for moment in moments]
        planned.extend(runs_of[:MOST_RUNS])
        every.extend(runs_of)
    planned.sort(key=lambda item: (item.at, item.record.name))
    every.sort(key=lambda item: (item.at, item.record.name))
    runs: list[AgendaRun] = [
        AgendaRun(
            schedule_id=item.record.id,
            name=item.record.name,
            bot=item.bot,
            at=item.at,
            time=datetime.fromtimestamp(item.at, tz=zone).strftime("%H:%M"),
            state="scheduled",
            cautions=_cautions(item.record, held_awake),
            overlaps=overlap,
        )
        for item, overlap in zip(planned, _overlaps(planned, every), strict=True)
    ]
    return Agenda(
        zone=zone.key,
        days=_by_day(runs, zone),
        more=tuple(more),
        held_awake=held_awake,
        catch_up_s=catch_up_s,
        overlap_s=OVERLAP_S,
    )


def _by_day(runs: Sequence[AgendaRun], zone: ZoneInfo) -> tuple[AgendaDay, ...]:
    days: dict[str, list[AgendaRun]] = {}
    for run in runs:
        days.setdefault(datetime.fromtimestamp(run.at, tz=zone).strftime("%Y-%m-%d"), []).append(run)
    return tuple(AgendaDay(date=date, runs=tuple(group)) for date, group in days.items())
