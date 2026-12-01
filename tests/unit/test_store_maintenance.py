"""Maintenance of real SQLite stores, exercised without a running daemon."""

import asyncio
from pathlib import Path

from dotagent.agent.continuity import new_ledger
from dotagent.agent.loop_state import LOOP_STATE_EVENT, LoopState, load_loop_state
from dotagent.agent.progress import new_watch
from dotagent.store.db import Store
from dotagent.store.maintenance import reclaim_space_at_start, reclaim_space_when_idle


async def test_retention_keeps_the_snapshot_the_resume_reader_uses(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.sqlite3", tmp_path / "images")
    try:
        # Cross batch boundaries with interleaved runs and another kind of event.
        for nudge in range(130):
            for run_id in ("first", "second"):
                state: LoopState = LoopState(ledger=new_ledger("Test goal"), watch=new_watch(), nudges=nudge)
                await store.add_event(run_id, LOOP_STATE_EVENT, state.model_dump(mode="json"))
        other = await store.add_event("first", "tool_call", {})
        assert await store.forget_superseded_events(LOOP_STATE_EVENT) == 258
        assert await store.forget_superseded_events(LOOP_STATE_EVENT) == 0
        for run_id in ("first", "second"):
            kept = await store.events_of_kind(run_id, LOOP_STATE_EVENT, 10)
            assert len(kept) == 1
            state_read: LoopState | None = await load_loop_state(store, run_id)
            assert state_read is not None and state_read.nudges == 129
        assert await store.last_event("first", "tool_call") == other
    finally:
        await store.close()


async def test_startup_compacts_a_legacy_store_and_later_passes_return_free_pages(tmp_path: Path) -> None:
    database: Path = tmp_path / "dot.sqlite3"
    store: Store = await Store.open(database, tmp_path / "images")
    try:
        kept = await store.add_event("keep", "tool_call", {"text": "still here"})
        thread = await store.create_thread("Task", "test")
        for run_id, reclaim in (("legacy", reclaim_space_at_start), ("incremental", reclaim_space_when_idle)):
            await store.add_event(run_id, LOOP_STATE_EVENT, {"text": "x" * (5 * 1024 * 1024)})
            await store.add_event(run_id, LOOP_STATE_EVENT, {"text": "latest"})
            assert await store.forget_superseded_events(LOOP_STATE_EVENT) == 1
            before: int = (await asyncio.to_thread(database.stat)).st_size
            assert await store.reclaimable_bytes() > 5_000_000

            run = await store.create_run(
                thread.id,
                "goal",
                "task",
                "ollama:m",
                None,
                "test",
                None,
                "standard",
                None,
                "ask",
                False,
                None,
                None,
                None,
            )
            await store.set_run_status(run.id, "running")
            await reclaim(store)
            assert (await asyncio.to_thread(database.stat)).st_size == before
            assert await store.reclaimable_bytes() > 5_000_000

            await store.finish_run(run.id, "done", "Finished")
            await reclaim(store)

            assert (await asyncio.to_thread(database.stat)).st_size < before / 2
            assert await store.reclaimable_bytes() == 0
            assert await store.last_event("keep", "tool_call") == kept
            latest = await store.last_event(run_id, LOOP_STATE_EVENT)
            assert latest is not None and latest.data == {"text": "latest"}
            assert await store.incremental_vacuum_enabled()
    finally:
        await store.close()
