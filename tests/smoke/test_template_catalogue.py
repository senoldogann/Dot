"""The catalogue of ready-made bots from outside Dot (item 2286), through the daemon's API in the real runtime: the
gallery lists Dot's own templates and, apart, the catalogue's, each with its category and its source; a catalogue
template's Use makes a bot with the tools the template names and no more, which keeps where its words came from, while
one of Dot's own still gets every tool (item 2242); every catalogue template can be made in this home (its tools are
all here). No model is called; the home is a throw-away directory."""

import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import pytest
import pytest_asyncio

from dotagent.agent.manager import RunManager
from dotagent.agent.template_catalogue import catalogue
from dotagent.agent.templates import TEMPLATES
from dotagent.config import AppConfig, load_default_config
from dotagent.evals.runner import eval_config, eval_environment, scratch_home
from dotagent.runtime import Runtime, close_runtime, open_runtime
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.tools.shell import read_login_env

pytestmark = pytest.mark.asyncio(loop_scope="module")

TOKEN: str = "MARKER-template-catalogue-token"
PORT: int = 18771


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def login_env() -> dict[str, str]:
    return await read_login_env(load_default_config().shell.login_env_timeout_s, ())


@asynccontextmanager
async def _client(login_env: dict[str, str]) -> AsyncIterator[tuple[Runtime, httpx.AsyncClient]]:
    """The API of a daemon in a throw-away home."""
    with scratch_home() as home, eval_environment(home, {}):
        config: AppConfig = eval_config(load_default_config())
        runtime: Runtime = await open_runtime(config, login_env)
        manager: RunManager = RunManager(runtime)
        try:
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
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=create_app(context)),
                base_url=f"http://127.0.0.1:{PORT}",
                headers={"Authorization": f"Bearer {TOKEN}"},
            ) as client:
                yield runtime, client
        finally:
            await manager.shutdown()
            await close_runtime(runtime)


async def test_the_catalogue_is_listed_apart_and_its_bot_gets_only_the_tools_it_names(
    login_env: dict[str, str],
) -> None:
    async with _client(login_env) as (runtime, client):
        own: httpx.Response = await client.get("/api/agent-templates")
        assert [entry["id"] for entry in own.json()] == [template.id for template in TEMPLATES]
        listed: httpx.Response = await client.get("/api/agent-templates/catalogue")
        assert listed.status_code == 200, listed.text
        entries: list[dict[str, object]] = listed.json()
        assert [entry["id"] for entry in entries] == [template.id for template in catalogue()]
        first: dict[str, object] = entries[0]
        assert isinstance(first["source"], dict) and first["source"]["licence"] == "MIT"
        assert first["category"] == catalogue()[0].category

        # Every catalogue template names only tools this home has: its Use cannot be refused for one.
        missing: dict[str, list[str]] = {
            template.id: sorted(set(template.tools) - set(runtime.registry.tools))
            for template in catalogue()
            if not set(template.tools) <= set(runtime.registry.tools)
        }
        assert missing == {}

        chosen = next(template for template in catalogue() if template.cron != "")
        made: httpx.Response = await client.post(f"/api/agent-templates/{chosen.id}/use")
        assert made.status_code == 201, made.text
        record: dict[str, object] = made.json()
        assert record["name"] == chosen.name
        assert record["tools"] == list(chosen.tools), "a catalogue bot gets the tools it names, not every tool"
        assert record["source"] == chosen.source.url
        assert record["instructions"] == chosen.instructions
        assert record["refuses"] == "\n".join(chosen.refuses)
        stored = await runtime.store.get_agent(str(record["id"]))
        assert stored.tools == chosen.tools and stored.source == chosen.source.url
        # Its Use adds no schedule: the page adds the one it suggests, switched off, when the owner asks.
        assert await runtime.store.list_schedules() == []

        dots: httpx.Response = await client.post(f"/api/agent-templates/{TEMPLATES[0].id}/use")
        assert dots.status_code == 201, dots.text
        assert dots.json()["tools"] == [], "one of Dot's own still gets every tool (item 2242)"
        assert dots.json()["source"] == ""

        nothing: httpx.Response = await client.post("/api/agent-templates/gbt-no-such-template/use")
        assert nothing.status_code == 404, nothing.text


async def test_a_new_bot_keeps_a_web_address_as_its_source_and_refuses_another_kind(
    login_env: dict[str, str],
) -> None:
    async with _client(login_env) as (_, client):
        body: dict[str, object] = {
            "name": "Digest",
            "role": "Reads links",
            "instructions": "Read the links I send and summarise them.",
            "model": "",
            "effort": None,
            "approvals": None,
            "tools": ["read_file", "web_fetch"],
            "source": "https://raw.githubusercontent.com/example/bots/main/digest.md",
        }
        made: httpx.Response = await client.post("/api/agents", json=body)
        assert made.status_code == 201, made.text
        assert made.json()["source"] == body["source"]
        refused: httpx.Response = await client.post(
            "/api/agents", json={**body, "name": "Other", "source": "file:///etc/passwd"}
        )
        assert refused.status_code == 422, refused.text
