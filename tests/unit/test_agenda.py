"""The routine agenda (item 2859): the coming week's runs of every enabled schedule, grouped by day, each as scheduled
with its bot and time, what may stop it starting, and the runs of other schedules within a few minutes of it."""

from collections.abc import AsyncIterator
from pathlib import Path
from typing import cast
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi import FastAPI

from dotagent.config import AppConfig, load_default_config
from dotagent.proactive.agenda import MOST_RUNS, OVERLAP_S, Agenda, AgendaRun, agenda
from dotagent.scheduler.plans import UNSET_OPTIONS, ScheduleRequest, create_schedule
from dotagent.server.context import ServerContext
from dotagent.server.routes_agenda import agenda_router
from dotagent.store.db import Store
from dotagent.store.models import AgentRecord, ScheduleOptions, ScheduleRecord

UTC: ZoneInfo = ZoneInfo("UTC")
# 2027-01-15 08:00:00 UTC.
NOW: float = 1_800_000_000.0
CATCH_UP_S: int = 21_600


@pytest.fixture
async def store(tmp_path: Path) -> AsyncIterator[Store]:
    opened: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        yield opened
    finally:
        await opened.close()


async def _schedule(
    store: Store,
    name: str,
    cron: str | None = "0 9 * * *",
    at: str | None = None,
    options: ScheduleOptions = UNSET_OPTIONS,
) -> ScheduleRecord:
    return await create_schedule(
        store,
        load_default_config().scheduler,
        UTC,
        ScheduleRequest(name=name, goal="Do it.", cron=None if at else cron, at=at, mode="task", options=options),
        NOW,
        None,
    )


def _agenda(records: list[ScheduleRecord], agents: list[AgentRecord] | None = None, held_awake: bool = True) -> Agenda:
    return agenda(records, agents or [], {}, UTC, NOW, held_awake, CATCH_UP_S)


def _runs(result: Agenda) -> list[AgendaRun]:
    return [run for day in result.days for run in day.runs]


async def test_runs_are_grouped_by_day_earliest_first_and_stop_at_seven_days(store: Store) -> None:
    daily: ScheduleRecord = await _schedule(store, "Digest", "0 9 * * *")
    weekly: ScheduleRecord = await _schedule(store, "Report", "30 7 * * 1")
    once: ScheduleRecord = await _schedule(store, "Dentist", at="2027-01-16T18:15")
    far: ScheduleRecord = await _schedule(store, "Later", at="2027-01-30T10:00")
    result: Agenda = _agenda([daily, weekly, once, far])
    assert [day.date for day in result.days] == [
        "2027-01-15",
        "2027-01-16",
        "2027-01-17",
        "2027-01-18",
        "2027-01-19",
        "2027-01-20",
        "2027-01-21",
    ]
    assert [(run.name, run.time) for run in result.days[0].runs] == [("Digest", "09:00")]
    assert [(run.name, run.time) for run in result.days[1].runs] == [("Digest", "09:00"), ("Dentist", "18:15")]
    # Monday 2027-01-18 at 07:30 comes before that day's digest.
    assert [(run.name, run.time) for run in result.days[3].runs] == [("Report", "07:30"), ("Digest", "09:00")]
    assert {run.state for run in _runs(result)} == {"scheduled"}
    assert "Later" not in {run.name for run in _runs(result)}
    assert result.zone == "UTC"
    assert (result.catch_up_s, result.overlap_s) == (CATCH_UP_S, OVERLAP_S)


async def test_a_switched_off_schedule_and_a_paused_bot_have_no_runs_and_a_bot_is_named(store: Store) -> None:
    paused_bot: AgentRecord = await store.create_agent("Sleeper", "Sleeps", "", None, "ask", (), None, None)
    live_bot: AgentRecord = await store.create_agent("Triage", "Triages", "", None, "ask", (), None, None)
    paused_bot = paused_bot.model_copy(update={"paused_at": NOW - 10})
    off: ScheduleRecord = (await _schedule(store, "Off")).model_copy(update={"enabled": False})
    asleep: ScheduleRecord = await _schedule(
        store, "Asleep bot", options=UNSET_OPTIONS.model_copy(update={"agent_id": paused_bot.id})
    )
    mail: ScheduleRecord = await _schedule(
        store, "Triage mail", options=UNSET_OPTIONS.model_copy(update={"agent_id": live_bot.id})
    )
    plain: ScheduleRecord = await _schedule(store, "Digest")
    runs: list[AgendaRun] = _runs(_agenda([off, asleep, mail, plain], [paused_bot, live_bot]))
    assert {(run.name, run.bot) for run in runs} == {("Triage mail", "Triage"), ("Digest", None)}


async def test_what_may_stop_a_run_starting_is_said(store: Store) -> None:
    watched: ScheduleRecord = (await _schedule(store, "Jobs")).model_copy(
        update={"options": UNSET_OPTIONS.model_copy(update={"watch": ("https://example.com/jobs",)})}
    )
    checked: ScheduleRecord = (await _schedule(store, "Disk", "0 10 * * *")).model_copy(
        update={"options": UNSET_OPTIONS.model_copy(update={"precheck": "disk.sh"})}
    )
    plain: ScheduleRecord = await _schedule(store, "Digest", "0 11 * * *")
    kept: dict[str, tuple[str, ...]] = {run.name: run.cautions for run in _runs(_agenda([watched, checked, plain]))}
    assert kept == {"Jobs": ("watch",), "Disk": ("check",), "Digest": ()}
    free: dict[str, tuple[str, ...]] = {
        run.name: run.cautions for run in _runs(_agenda([watched, plain], held_awake=False))
    }
    assert free == {"Jobs": ("watch", "asleep"), "Digest": ("asleep",)}
    assert _agenda([plain], held_awake=False).held_awake is False


async def test_runs_of_different_schedules_within_a_few_minutes_are_flagged_on_both(store: Store) -> None:
    first: ScheduleRecord = await _schedule(store, "Backup", "0 9 * * *")
    second: ScheduleRecord = await _schedule(store, "Digest", "3 9 * * *")
    far: ScheduleRecord = await _schedule(store, "Report", "30 9 * * *")
    again: ScheduleRecord = await _schedule(store, "Hourly", "0 * * * *")
    runs: list[AgendaRun] = _runs(_agenda([first, second, far]))
    assert {run.name: run.overlaps for run in runs} == {"Backup": ("Digest",), "Digest": ("Backup",), "Report": ()}
    # A schedule never overlaps itself, however often it fires.
    assert {run.overlaps for run in _runs(_agenda([again])) if run.time != "09:00"} == {()}
    nine: AgendaRun = next(run for run in _runs(_agenda([again, first])) if run.name == "Backup")
    assert nine.overlaps == ("Hourly",)
    # Past the runs listed of the hourly schedule, its firings still overlap: every Backup of the week says so.
    every_nine: list[AgendaRun] = [run for run in _runs(_agenda([again, first])) if run.name == "Backup"]
    assert len(every_nine) == 7
    assert {run.overlaps for run in every_nine} == {("Hourly",)}


async def test_a_schedule_that_fires_very_often_lists_a_few_runs_and_says_it_has_more(store: Store) -> None:
    busy: ScheduleRecord = await _schedule(store, "Busy", "*/10 * * * *")
    plain: ScheduleRecord = await _schedule(store, "Digest")
    result: Agenda = _agenda([busy, plain])
    assert len([run for run in _runs(result) if run.name == "Busy"]) == MOST_RUNS
    assert len([run for run in _runs(result) if run.name == "Digest"]) == 7
    assert result.more == ("Busy",)
    assert _agenda([plain]).more == ()


class _Runtime:
    def __init__(self, store: Store) -> None:
        config: AppConfig = load_default_config()
        self.store: Store = store
        self.schedule_zone: ZoneInfo = UTC
        self.config: AppConfig = config.model_copy(
            update={"daemon": config.daemon.model_copy(update={"keep_awake": False})}
        )


class _Context:
    def __init__(self, store: Store) -> None:
        self.runtime: _Runtime = _Runtime(store)


async def test_the_route_answers_the_week_and_changes_nothing(store: Store) -> None:
    await _schedule(store, "Digest")
    off: ScheduleRecord = await _schedule(store, "Off")
    await store.set_schedule_enabled(off.id, False, None)
    app: FastAPI = FastAPI()
    app.include_router(agenda_router(cast(ServerContext, _Context(store))))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://dot") as client:
        answer: httpx.Response = await client.get("/api/standing-orders/agenda")
        wrote: httpx.Response = await client.post("/api/standing-orders/agenda", json={})
    assert answer.status_code == 200
    body: dict[str, object] = answer.json()
    assert set(body) == {"zone", "days", "more", "held_awake", "catch_up_s", "overlap_s"}
    assert body["held_awake"] is False
    runs: list[dict[str, object]] = [run for day in body["days"] for run in day["runs"]]  # type: ignore[attr-defined]
    assert {run["name"] for run in runs} == {"Digest"}
    assert runs[0]["cautions"] == ["asleep"]
    assert set(runs[0]) == {"schedule_id", "name", "bot", "at", "time", "state", "cautions", "overlaps"}
    assert wrote.status_code == 405
