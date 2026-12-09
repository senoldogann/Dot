"""The planner's statistics (item 647): a store keeps them, so that SQLite reads a run's events of one kind
through that run's events, not through the events of that kind of every run, which grew slower with the history."""

import asyncio
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from structlog.testing import capture_logs

from dotagent.store import stats
from dotagent.store.db import Store

RUNS: int = 60
EVENTS_PER_KIND: int = 30
KINDS: tuple[str, ...] = ("model_call", "tool_call", "tool_result", "assistant")


def _fill(path: Path) -> None:
    """A history of many runs, each with many events of a few kinds, as a Mac's after some weeks."""
    with closing(sqlite3.connect(path)) as connection:
        for number in range(RUNS):
            run_id: str = f"run_{number:03d}"
            connection.execute(
                "INSERT INTO runs(id, thread_id, goal, mode, model, status, created_at, finished_at, result, steps,"
                " input_tokens, output_tokens, source) VALUES(?, 'thr_1', 'g', 'chat', 'm', 'done', ?, ?, '', 1, 0,"
                " 0, 'chat')",
                (run_id, float(number), float(number) + 1),
            )
            connection.executemany(
                "INSERT INTO events(run_id, ts, kind, data) VALUES(?, ?, ?, '{}')",
                [(run_id, float(number), kind) for kind in KINDS for _ in range(EVENTS_PER_KIND)],
            )
        connection.commit()


def _event_plan(path: Path) -> tuple[list[str], bool]:
    """The bill's plan and whether the store has recorded planner statistics for its event rows."""
    sql: str = stats._CALLS_SQL.format(scope=stats._RUN_SCOPE)
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as connection:
        rows = connection.execute(f"EXPLAIN QUERY PLAN {sql}", ("run_007", stats.CALL_EVENT)).fetchall()
        has_statistics_table = connection.execute("SELECT 1 FROM sqlite_master WHERE name = 'sqlite_stat1'").fetchone()
        has_event_statistics: bool = (
            has_statistics_table is not None
            and connection.execute("SELECT 1 FROM sqlite_stat1 WHERE tbl = 'events'").fetchone() is not None
        )
    return [str(row[3]) for row in rows], has_event_statistics


def _assert_run_kind_seek(plan: list[str]) -> None:
    # A kind-only index visits events from every run; a run-only index still scans other kinds in the run.
    (event_read,) = [step for step in plan if step.startswith(("SEARCH e ", "SCAN e "))]
    assert event_read.startswith(("SEARCH e USING INDEX ", "SEARCH e USING COVERING INDEX ")), plan
    assert event_read.endswith("(run_id=? AND kind=?)"), plan


async def test_a_store_opened_on_a_long_history_reads_a_runs_events_through_that_run(tmp_path: Path) -> None:
    path: Path = tmp_path / "dot.sqlite3"
    await (await Store.open(path, tmp_path / "screenshots")).close()
    _fill(path)
    # The composite index gives a bounded seek even before the store has statistics about the populated event table.
    before, had_statistics = _event_plan(path)
    assert not had_statistics
    _assert_run_kind_seek(before)
    store: Store = await Store.open(path, tmp_path / "screenshots")
    try:
        after, has_statistics = _event_plan(path)
    finally:
        await store.close()
    assert has_statistics
    _assert_run_kind_seek(after)


async def test_relay_polls_the_occupied_index_and_returns_other_owners_in_order(tmp_path: Path) -> None:
    path: Path = tmp_path / "dot.sqlite3"
    screenshots: Path = tmp_path / "screenshots"
    await (await Store.open(path, screenshots)).close()
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("DROP INDEX IF EXISTS runs_occupied")
        connection.executemany(
            "INSERT INTO runs(id, thread_id, goal, mode, model, status, created_at, result, steps,"
            " input_tokens, output_tokens, source, owner)"
            " VALUES(?, 'thr', '', 'task', 'm', ?, ?, '', 0, 0, 0, 'test', ?)",
            [
                *((f"done_{n}", "done", n, "other") for n in range(10_000)),
                ("z", "running", 10_000, "other"),
                ("b", "ending", 10_001, "another"),
                ("a", "blocked", 10_001, "other"),
                ("local", "queued", 10_002, "mine"),
                ("legacy", "queued", 10_003, None),
            ],
        )
    store: Store = await Store.open(path, screenshots)
    queries: list[str] = []
    try:
        await store._db.set_trace_callback(queries.append)
        runs = await store.working_runs_of_others("mine")
        assert [(run.run_id, run.thread_id, run.owner) for run in runs] == [
            ("z", "thr", "other"),
            ("a", "thr", "other"),
            ("b", "thr", "another"),
        ]
        (poll,) = queries
        plan = await store._all(f"EXPLAIN QUERY PLAN {poll}", ())
        assert any("USING INDEX runs_occupied" in row["detail"] for row in plan), [row["detail"] for row in plan]
    finally:
        await store.close()


async def test_statistics_that_fail_at_the_close_are_logged_and_the_store_closes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another process holding the database past the busy timeout fails the statistics of a close: that is logged, and
    the store closes all the same (the next open makes them)."""
    store: Store = await Store.open(tmp_path / "dot.sqlite3", tmp_path / "screenshots")
    execute = store._db.execute

    def busy(sql: str, *args: object) -> object:
        if sql == "PRAGMA optimize":
            raise sqlite3.OperationalError("database is locked")
        return execute(sql, *args)

    monkeypatch.setattr(store._db, "execute", busy)
    with capture_logs() as logs:
        await store.close()
    assert [entry["event"] for entry in logs] == ["store_optimize_failed"]
    assert logs[0]["error"] == "database is locked"
    assert not store._db._running


async def test_a_close_cancelled_while_it_makes_the_statistics_still_closes_the_connection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Shutdown that cancels the close while SQLite waits for the database: the connection's thread, which is not a
    daemon, ends all the same, or it would keep the process alive (item 556)."""
    store: Store = await Store.open(tmp_path / "dot.sqlite3", tmp_path / "screenshots")
    execute = store._db.execute

    def cancelled(sql: str, *args: object) -> object:
        if sql == "PRAGMA optimize":
            raise asyncio.CancelledError
        return execute(sql, *args)

    monkeypatch.setattr(store._db, "execute", cancelled)
    with pytest.raises(asyncio.CancelledError):
        await store.close()
    assert not store._db._running


async def test_a_store_closed_twice_closes_quietly_the_second_time(tmp_path: Path) -> None:
    """A second close was a step that did nothing; the statistics made at a close (item 647) must not make it fail."""
    store: Store = await Store.open(tmp_path / "dot.sqlite3", tmp_path / "screenshots")
    await store.close()
    await store.close()
    assert not store._db._running
