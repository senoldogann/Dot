"""The menu bar count (item 2172): the numbers of the Activity view's waiting and working sections, read without the
rest of the view. The desktop shell asks it every second with an 800 ms limit and shows "Dot is not running" after ten
slow answers in a row; built from the whole view, it read the latest tool result of each of the 60 newest runs, which
took seconds while other work held the daemon's one connection to the database."""

from pathlib import Path

from dotagent.agent.manager import RunManager
from dotagent.server.activity import activity_count, current_activity
from dotagent.server.views import ActivityCount, ActivityView
from dotagent.store.db import Store
from dotagent.store.models import RunRecord, ThreadRecord

_ENDED_TODAY: int = 60


class _Live:
    """The part of the run manager the activity reads: which runs work here, and which of them the owner holds."""

    def __init__(self, active: list[str], held: set[str]) -> None:
        self._active: list[str] = active
        self._held: set[str] = held

    def active_run_ids(self) -> list[str]:
        return list(self._active)

    def elsewhere_run_ids(self) -> list[str]:
        return []

    def held(self, run_id: str) -> bool:
        return run_id in self._held


async def _run(store: Store, thread: ThreadRecord, goal: str) -> RunRecord:
    return await store.create_run(
        thread.id, goal, "task", "m:m", None, "test", "medium", "standard", None, "ask", False, None, None, None
    )


async def test_the_count_matches_the_views_sections_and_reads_no_run_events(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.sqlite3", tmp_path / "shots")
    try:
        thread: ThreadRecord = await store.create_thread("Work", "test")
        for number in range(_ENDED_TODAY):
            ended: RunRecord = await _run(store, thread, f"Ended {number}")
            await store.add_event(ended.id, "tool_result", {"tool": "shell", "ok": True, "text": "x" * 4000})
            await store.finish_run(ended.id, "done", "ok")
        asking: RunRecord = await _run(store, thread, "Asks")
        await store.create_approval(asking.id, "ask_user", "Which colour?", "question", {})
        holding: RunRecord = await _run(store, thread, "Held")
        working: RunRecord = await _run(store, thread, "Works")
        live: _Live = _Live([asking.id, holding.id, working.id], {holding.id})
        manager: RunManager = live  # type: ignore[assignment]  # the activity reads only these three methods

        statements: list[str] = []
        await store._db.set_trace_callback(statements.append)  # what the count asks of SQLite
        count: ActivityCount = await activity_count(store, manager)
        await store._db.set_trace_callback(None)

        view: ActivityView = await current_activity(store, manager)
        assert view.recent  # the view reads the ended runs and their latest tool results; the count does not
        assert count == ActivityCount(waiting=len(view.waiting), working=len(view.working), state="waiting")
        assert (count.waiting, count.working) == (2, 1)
        assert not [statement for statement in statements if "events" in statement]
        assert len(statements) < 10, statements
    finally:
        await store.close()
