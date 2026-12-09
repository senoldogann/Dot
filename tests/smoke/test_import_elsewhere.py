"""Batch skill and server imports still preserve selections and report conflicts after the web screen is removed."""

import asyncio
import json
import time
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio

from dotagent.agent.manager import RunManager
from dotagent.config import load_config
from dotagent.core.paths import added_servers_path, skills_dir
from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config

pytestmark = pytest.mark.asyncio(loop_scope="module")

TOKEN: str = "import-elsewhere-token"


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[Runtime]:
    """A runtime in a throw-away home on the scripted model."""
    home: Path = tmp_path_factory.mktemp("home")
    (home / "config.toml").write_text(
        f'[browser]\nheadless = true\n\n[models]\nmain = "{SCRIPTED_MODEL}"\n\n[agent]\ngoal_mode = false',
        encoding="utf-8",
    )
    patch: pytest.MonkeyPatch = pytest.MonkeyPatch()
    patch.setenv("DOT_HOME", str(home))
    patch.setenv("DOT_CHROME_DIR", str(tmp_path_factory.mktemp("chrome")))
    built: Runtime = await build_runtime(load_config(home / "config.toml"))
    try:
        yield built
    finally:
        await close_runtime(built)
        patch.undo()


@pytest_asyncio.fixture(loop_scope="module")
async def served(runtime: Runtime) -> AsyncIterator[str]:
    """The address of a real server over the runtime."""
    manager: RunManager = RunManager(runtime)
    try:
        stopping: asyncio.Event = asyncio.Event()
        listener = bind_listener("127.0.0.1", 0)
        port: int = listener.getsockname()[1]
        context: ServerContext = ServerContext(
            runtime=runtime,
            manager=manager,
            scheduler=None,
            token=TOKEN,
            host="127.0.0.1",
            port=port,
            started_at=time.time(),
            stopping=stopping,
        )
        server: DotServer = DotServer(serving_config(create_app(context)), stopping)
        serving: asyncio.Task[None] = asyncio.create_task(server.serve(sockets=[listener]))
        while not server.started:
            assert not serving.done(), "the server stopped while starting"
            await asyncio.sleep(0.05)
        try:
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            stopping.set()
            await serving
    finally:
        await manager.shutdown()


def _skill(folder: Path, name: str, description: str) -> None:
    (folder / name).mkdir(parents=True)
    (folder / name / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {description}\n---\nFollow the steps.\n", encoding="utf-8"
    )


def _other_agents(home: Path) -> None:
    """Two skills of Claude Code, one of Codex (named as one of Claude Code's) and a server of Claude Desktop."""
    _skill(home / ".claude" / "skills", "pdf-tools", "Fill and merge PDF forms.")
    _skill(home / ".claude" / "skills", "csv-clean", "Clean a CSV file.")
    _skill(home / ".codex" / "skills", "pdf-tools", "Split PDF files into pages.")
    desktop: Path = home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    desktop.parent.mkdir(parents=True)
    desktop.write_text(json.dumps({"mcpServers": {"notion": {"command": "npx", "args": ["-y", "notion-mcp"]}}}))


async def test_import_adds_what_the_owner_chose_and_says_what_it_could_not(
    served: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    await asyncio.to_thread(_other_agents, tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    items = [
        {"kind": "skill", "agent": "Claude Code", "name": "pdf-tools"},
        {"kind": "skill", "agent": "Claude Code", "name": "csv-clean"},
        {"kind": "skill", "agent": "Codex", "name": "pdf-tools"},
        {"kind": "server", "agent": "Claude Desktop", "name": "notion"},
    ]
    async with httpx.AsyncClient(base_url=served, headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        response = await client.post("/api/skills/elsewhere/import", json={"items": items})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["added"] == [items[0], items[1], items[3]]
    assert result["refused"] == [
        {"item": items[2], "reason": "Dot's skills folder already holds pdf-tools"},
    ]
    # The products of the import are persisted, not just reported in the response.
    copied: list[str] = sorted(path.name for path in skills_dir().iterdir() if not path.name.startswith("."))
    assert copied == ["csv-clean", "pdf-tools"]
    added: object = json.loads(added_servers_path().read_text(encoding="utf-8"))
    assert isinstance(added, dict) and [server["name"] for server in added["servers"]] == ["notion"]


async def test_an_import_names_each_item_once(served: str) -> None:
    item: dict[str, str] = {"kind": "skill", "agent": "Claude Code", "name": "pdf-tools"}
    async with httpx.AsyncClient(base_url=served, headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        twice: httpx.Response = await client.post("/api/skills/elsewhere/import", json={"items": [item, item]})
        none: httpx.Response = await client.post("/api/skills/elsewhere/import", json={"items": []})
    assert (twice.status_code, none.status_code) == (422, 422), (twice.text, none.text)
    assert "an item is named more than once" in twice.text
