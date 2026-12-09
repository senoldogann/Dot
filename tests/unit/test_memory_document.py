"""One Memory document, using the real routes and a throwaway SQLite database."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from dotagent.config import load_config
from dotagent.core.errors import DotError
from dotagent.memory.document import tidy_memory
from dotagent.memory.lifecycle import trash_of
from dotagent.memory.service import MemoryIndex
from dotagent.server.app import status_for
from dotagent.server.context import ServerContext
from dotagent.server.routes_data import memories_router
from dotagent.store.db import Store
from dotagent.store.maintenance import maintain_store


@asynccontextmanager
async def _index(tmp_path: Path) -> AsyncIterator[MemoryIndex]:
    store = await Store.open(tmp_path / "store.db", tmp_path / "images")
    try:
        yield MemoryIndex(store=store, embedder=None, config=load_config(tmp_path / "config.toml").memory)
    finally:
        await store.close()


async def _answer(_request: Request, error: Exception) -> JSONResponse:
    assert isinstance(error, DotError)
    return JSONResponse({"error": str(error)}, status_code=status_for(error))


async def test_the_document_reads_groups_edits_and_forgets_only_the_seen_version(tmp_path: Path) -> None:
    async with _index(tmp_path) as index:
        app = FastAPI()
        app.include_router(memories_router(cast(ServerContext, SimpleNamespace(runtime=SimpleNamespace(memory=index)))))
        app.add_exception_handler(DotError, _answer)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://dot") as client:
            records: dict[str, str] = {}
            for section, text, tags in (
                ("facts", "The garden has roses.", ["status"]),
                ("preferences", "Short answers, please.", ["preference"]),
                ("commitments", "Send the list on Monday.", ["commitment"]),
            ):
                answer = await client.post("/api/memories", json={"content": text, "tags": tags})
                assert answer.status_code == 201
                records[answer.json()["record"]["id"]] = section
            document = (await client.get("/api/memories")).json()
            assert document["sections"] == records
            original = next(row for row in document["items"] if records[row["id"]] == "facts")
            path = f"/api/memories/{original['id']}"
            seen = {"updated_at": original["updated_at"]}
            changed = await client.patch(path, params=seen, json={"content": "The garden has tulips.", "tags": []})
            assert changed.status_code == 200 and changed.json()["content"] == "The garden has tulips."
            assert (
                await client.patch(path, params=seen, json={"content": "An old edit", "tags": []})
            ).status_code == 409
            assert (
                await client.patch(path, params={"updated_at": "nan"}, json={"content": "Invalid"})
            ).status_code == 422
            assert (await client.delete(path, params={"updated_at": "nan"})).status_code == 422
            assert (await client.delete(path, params=seen)).status_code == 409
            assert (await client.delete(path, params={"updated_at": changed.json()["updated_at"]})).status_code == 200
            assert (await client.get(path)).status_code == 404
        assert [item.record.content for item in await trash_of(index)] == ["The garden has tulips."]


async def test_the_daily_tidy_keeps_the_right_copy_and_never_touches_protected_notes(tmp_path: Path) -> None:
    async with _index(tmp_path) as index:
        store = index.store
        now = datetime(2026, 12, 9, 12, 0).timestamp()
        long_expired = now - (index.config.forget_after_days + 10) * 86400
        older = await store.add_memory("The pond has ducks.", ("status",), "run_one", None, None, False)
        newer = await store.add_memory("The pond has ducks.", ("status",), "run_one", None, None, False)
        other = await store.add_memory("The pond has ducks.", ("status",), "run_one", "helper", None, False)
        expired, _ = await store.add_memory_once(
            "The meeting is Friday.", ("status",), "run_one", None, None, long_expired, False
        )
        commitment, _ = await store.add_memory_once(
            "Send the list on Monday.", ("status", "commitment"), "run_one", None, None, long_expired, False
        )
        pinned, _ = await store.add_memory_once(
            "This address should stay.", ("status",), "run_one", None, None, long_expired, False
        )
        await store.set_memory_pin(pinned.id, now)
        owner = await store.add_memory("My garden has tulips.", ("status",), None, None, None, False)
        # The real maintenance call does the tidy without a second scheduler or any model call.
        await maintain_store(store, index, now)
        assert {item.record.id for item in await trash_of(index)} == {older.id, expired.id}
        for kept in (newer, other, commitment, pinned, owner):
            assert (await store.get_memory(kept.id)).id == kept.id
        # A note written after the first pass waits until the next day. Two concurrent calls cannot double the pass.
        later, _ = await store.add_memory_once(
            "Another expired note.", ("status",), "run_one", None, None, long_expired, False
        )
        assert await tidy_memory(index, now + 1) == 0
        assert (await store.get_memory(later.id)).id == later.id
        async with _index(tmp_path) as other_index:
            both = await asyncio.gather(tidy_memory(index, now + 86400), tidy_memory(other_index, now + 86400))
        assert sorted(both) == [0, 1]
        assert {item.record.id for item in await trash_of(index)} == {older.id, expired.id, later.id}
