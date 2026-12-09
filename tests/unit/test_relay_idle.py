"""An idle relay reads only the watermark, without losing a command's final events."""

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from dotagent.agent.manager import RunManager
from dotagent.agent.owners import RunOwner
from dotagent.config import load_default_config
from dotagent.events import EventBus
from dotagent.runtime import Runtime
from dotagent.store.db import Store


async def test_an_idle_relay_does_not_read_event_pages_or_working_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    owners: Path = tmp_path / "owners"
    monkeypatch.setattr("dotagent.agent.manager.run_owners_dir", lambda: owners)
    store: Store = await Store.open(tmp_path / "store.db", tmp_path / "images")
    local: RunOwner = RunOwner(owners)
    remote: RunOwner = RunOwner(owners)
    bus: EventBus = EventBus(store)
    manager: RunManager = RunManager(
        cast(
            Runtime,
            SimpleNamespace(
                config=load_default_config(),
                store=store,
                bus=bus,
                approvals=SimpleNamespace(answering=asyncio.Lock()),
                terminals=SimpleNamespace(watch=lambda _: None),
            ),
        )
    )
    manager._owner = local
    followed: list[str] = []

    async def follow_queue(run, _status):
        followed.append(run.id)

    monkeypatch.setattr(manager, "_follow_queue", follow_queue)
    try:
        thread = await store.create_thread("Relay", "test")
        run = await store.create_run(
            thread.id, "Work", "task", "m:m", None, "test", "medium", "standard", None, "ask", False, None, remote.id
        )
        cursor: int = await store.last_event_id()
        assert await manager._relay_once(cursor) == cursor
        assert manager.elsewhere_run_ids() == [run.id]

        # A command can finish and release its lock in between relay ticks. Its final event still advances its chat.
        await store.finish_run(run.id, "done", "Finished")
        ended = await store.add_event(run.id, "run_finished", {"status": "done"})
        remote.release()
        async with bus.subscribe(run.id) as subscription:
            assert await manager._relay_once(cursor) == ended.id
            assert subscription.queue.get_nowait() == ended
        assert manager.elsewhere_run_ids() == []
        assert followed == [run.id]

        statements: list[str] = []
        await store._db.set_trace_callback(statements.append)
        assert await manager._relay_once(ended.id) == ended.id
        assert len(statements) == 1
        assert "MAX(id)" in statements[0]
    finally:
        if (owners / f"{remote.id}.lock").exists():
            remote.release()
        local.release()
        await store.close()
