"""Checking a phone's delivery receipt reads the same record as the keyed send but never renews its claim."""

import time
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import httpx
from fastapi import FastAPI

from dotagent.config import load_default_config
from dotagent.server.context import ServerContext
from dotagent.server.routes_queue import queue_router
from dotagent.store.db import Store
from dotagent.store.models import SentMessage


async def test_a_receipt_confirms_the_right_send_and_never_takes_a_claim(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.sqlite3", tmp_path / "shots")
    try:
        runtime = SimpleNamespace(store=store, config=load_default_config())
        app = FastAPI()
        app.include_router(queue_router(cast(ServerContext, SimpleNamespace(runtime=runtime))))
        now: float = time.time()
        original: float = now - 121
        assert await store.claim_sent("queue:message-key", original, original - 120, original - 86_400) is None
        thread = await store.create_thread("Notes", "ui")
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://dot") as client:
            params = {"kind": "queue", "key": "message-key", "thread_id": thread.id}
            pending: httpx.Response = await client.get("/api/outbox/receipt", params=params)
            assert pending.status_code == 200 and pending.json()["accepted"] is False
            claim: SentMessage | None = await store.claim_sent("queue:message-key", now, original - 1, now - 86_400)
            assert claim is not None and claim.sent_at == original and claim.target is None
            await store.settle_sent("queue:message-key", "steered:run_first")
            receipt: httpx.Response = await client.get("/api/outbox/receipt", params=params)
            assert receipt.status_code == 200
            assert receipt.json()["accepted"] is True
            assert receipt.json()["queue"]["steered_run_id"] == "run_first"
            other_kind: httpx.Response = await client.get("/api/outbox/receipt", params={**params, "kind": "steer"})
            assert other_kind.json()["accepted"] is False
    finally:
        await store.close()
