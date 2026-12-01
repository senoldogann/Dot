"""What Dot knows about you (item 2297) through the API, on a real runtime with no model service: the notes about the
owner (the owner section has its own route), how many of them wait for a look (also on the notes' page, for Settings ›
Memory's row), and a note said to be right in one tap, which a stale page cannot do."""

import asyncio
import time
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio

from dotagent.agent.manager import RunManager
from dotagent.config import load_config
from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.store.models import MemoryRecord

pytestmark = pytest.mark.asyncio(loop_scope="module")

TOKEN: str = "about-you-token"
PORT: int = 18791


@pytest_asyncio.fixture(loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Runtime]:
    """A runtime in a home of its own, with no embedding model."""
    home: Path = tmp_path_factory.mktemp("home")
    (home / "config.toml").write_text(
        f'[models]\nmain = "{SCRIPTED_MODEL}"\n\n[memory]\nembed_enabled = false\n', encoding="utf-8"
    )
    monkeypatch.setenv("DOT_HOME", str(home))
    built: Runtime = await build_runtime(load_config(home / "config.toml"))
    try:
        yield built
    finally:
        await close_runtime(built)


@pytest_asyncio.fixture(loop_scope="module")
async def client(runtime: Runtime) -> AsyncIterator[httpx.AsyncClient]:
    manager: RunManager = RunManager(runtime)
    context: ServerContext = ServerContext(
        runtime=runtime,
        manager=manager,
        scheduler=None,
        token=TOKEN,
        host="127.0.0.1",
        port=PORT,
        started_at=time.time(),
        stopping=asyncio.Event(),
    )
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(context)),
            base_url=f"http://127.0.0.1:{PORT}",
            headers={"Authorization": f"Bearer {TOKEN}"},
        ) as opened:
            yield opened
    finally:
        await manager.shutdown()


async def test_the_notes_about_you_are_listed_and_one_is_said_to_be_right(
    runtime: Runtime, client: httpx.AsyncClient
) -> None:
    store = runtime.store
    profile: MemoryRecord = await store.add_memory("The user is a student.", ("user",), "run_1", None, None, True)
    await store.set_memory_kind(profile.id, "profile", "run")
    fact: MemoryRecord = await store.add_memory("The user's site runs on Vercel.", ("site",), "run_1", None, None, True)
    await store.set_memory_kind(fact.id, "fact", "run")
    other: MemoryRecord = await store.add_memory("Mail goes out at nine.", ("mail",), "run_1", None, None, True)
    await store.set_memory_kind(other.id, "workflow", "run")

    about: httpx.Response = await client.get("/api/memories/about-you")
    assert about.status_code == 200, about.text
    body = about.json()
    assert [note["id"] for note in body["notes"]] == [profile.id, fact.id]
    assert body["to_check"] == 2
    page: httpx.Response = await client.get("/api/memories", params={"limit": 1})
    assert page.json()["to_check"] == 2

    stale: httpx.Response = await client.post(
        f"/api/memories/{profile.id}/vouch", json={"updated_at": profile.updated_at - 1.0}
    )
    assert stale.status_code == 409, stale.text
    assert (await store.get_memory(profile.id)).tainted
    gone: httpx.Response = await client.post("/api/memories/no-such-note/vouch", json={"updated_at": 1.0})
    assert gone.status_code == 404, gone.text

    right: httpx.Response = await client.post(
        f"/api/memories/{profile.id}/vouch", json={"updated_at": profile.updated_at}
    )
    assert right.status_code == 200, right.text
    assert right.json()["tainted"] is False and right.json()["content"] == profile.content
    assert (await client.get("/api/memories/about-you")).json()["to_check"] == 1
