"""Maintenance of real SQLite stores, exercised without a running daemon."""

from pathlib import Path

from dotagent.agent.continuity import new_ledger
from dotagent.agent.loop_state import LOOP_STATE_EVENT, LoopState, load_loop_state
from dotagent.agent.progress import new_watch
from dotagent.store.db import Store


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
