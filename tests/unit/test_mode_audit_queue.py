"""Item 2579: a queued mode decision survives a restart and does not change if the message is edited."""

from pathlib import Path

from dotagent.agent.mode_words import resolve_mode_with_reason
from dotagent.store.db import Store
from dotagent.store.models import NO_PICKS


async def test_a_queued_mode_audit_survives_reload_edit_and_move_until_the_run_takes_it(tmp_path: Path) -> None:
    db, images = tmp_path / "dot.db", tmp_path / "images"
    goal = "Don't change anything, just find the bug"
    mode, audit = resolve_mode_with_reason("auto", goal)
    store = await Store.open(db, images)
    try:
        thread = await store.create_thread("Task", "ui")
        queued = await store.add_queued(
            thread.id, goal, [], mode, None, None, "standard", None, NO_PICKS, None, None, None, "ui", mode_audit=audit
        )
        assert "mode_audit" not in queued.model_dump()
    finally:
        await store.close()

    store = await Store.open(db, images)
    try:
        await store.edit_queued(queued.id, "Tell me about the typo")
        taken = await store.take_queued(queued.id)
        assert taken.mode == "research" and taken.mode_audit == audit
        assert await store.kv_get(f"queued_mode:{queued.id}") is None
        await store.put_back_queued(taken)
        claimed = await store.claim_queued(thread.id, "process")
        assert claimed is not None
        assert claimed.mode == "research" and claimed.mode_audit == audit
        await store.drop_claimed(thread.id)
        assert await store.list_queued(thread.id) == []
        assert await store.kv_get(f"queued_mode:{queued.id}") is None
    finally:
        await store.close()
