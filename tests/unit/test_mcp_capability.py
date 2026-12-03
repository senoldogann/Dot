"""What a run and the owner are told when an MCP server needs a confirmation this client will not give, and what is
kept of a send (a local server, no network).

A read that asks for a confirmation is still declined. A pure confirmation of a send the gate already let through is
still confirmed, and nothing extra is asked. A send the server refuses because the client did not provide its
confirmation, and a send whose confirmation is not one Dot answers, wait as a draft the owner sends.
"""

import asyncio
import json
import os
import sys
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
import pytest_asyncio

from dotagent.agent.verify import new_facts
from dotagent.config import AppConfig, load_config
from dotagent.core.paths import ensure_layout, workspace_dir
from dotagent.core.types import JsonObject
from dotagent.events import EventBus
from dotagent.mcp.hub import McpHub, open_hub
from dotagent.policy.types import ActionInfo
from dotagent.store.db import Store
from dotagent.store.models import DraftRecord
from dotagent.tools.base import RegisteredTool, ToolResult
from dotagent.tools.context import ToolContext
from dotagent.tools.mcp import build_mcp_tools

pytestmark = [pytest.mark.asyncio(loop_scope="module"), pytest.mark.usefixtures("environment")]

FIXTURE: Path = Path(__file__).resolve().parent.parent / "fixtures" / "mcp_capability_server.py"
_NEED: str = "The server needs a confirmation form before it will do this, and this client did not provide it."
_READ_NEED: str = "the server needs a confirmation before it will finish this"
_KEPT: str = "Nothing has been sent"


class _Allowing:
    """Stands in for the run gate: lets every action through, as an owner's yes or a yolo run does."""

    async def authorize(self, info: ActionInfo) -> str:
        return ""

    def add_instruction(self, text: str) -> None:
        return None


@pytest.fixture(scope="module")
def home(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root: Path = tmp_path_factory.mktemp("home")
    table: str = "\n".join(
        [
            "[browser]",
            "headless = true",
            "",
            "[agent]",
            "playbooks = false",
            "",
            "[memory]",
            "embed_enabled = false",
            "",
            "[builtin_mcp]",
            "web_research = false",
            "",
            "[[mcp]]",
            'name = "gmail"',
            f"command = {json.dumps(sys.executable)}",
            f"args = [{json.dumps(str(FIXTURE))}]",
            "call_timeout_s = 10",
        ]
    )
    (root / "config.toml").write_text(table + "\n", encoding="utf-8")
    return root


@pytest.fixture(scope="module")
def environment(home: Path, tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    patch: pytest.MonkeyPatch = pytest.MonkeyPatch()
    patch.setenv("DOT_HOME", str(home))
    patch.setenv("DOT_LOG_DIR", str(home / "logs"))
    patch.setenv("DOT_CHROME_DIR", str(tmp_path_factory.mktemp("chrome")))
    ensure_layout()
    yield
    patch.undo()


class _Runtime:
    """The parts of a runtime a connector call reads: the store, the bus and the configuration."""

    def __init__(self, store: Store, bus: EventBus, config: AppConfig) -> None:
        self.store: Store = store
        self.bus: EventBus = bus
        self.config: AppConfig = config
        self.builtin_names: frozenset[str] = frozenset()


class _Session:
    def __init__(self, runtime: _Runtime, hub: McpHub, tools: dict[str, RegisteredTool]) -> None:
        self.runtime: _Runtime = runtime
        self.hub: McpHub = hub
        self.tools: dict[str, RegisteredTool] = tools


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def session(home: Path, environment: None) -> AsyncIterator[_Session]:
    config: AppConfig = load_config(home / "config.toml")
    store: Store = await Store.open(home / "dot.sqlite3", home / "screenshots")
    bus: EventBus = EventBus(store)
    hub: McpHub = await open_hub(config.mcp, dict(os.environ))
    tools: dict[str, RegisteredTool] = {tool.spec.name: tool for tool in build_mcp_tools(hub)}
    try:
        assert "mcp__gmail__send_message" in tools, hub.failures
        yield _Session(_Runtime(store, bus, config), hub, tools)
    finally:
        await hub.close()
        await store.close()


async def _call(session: _Session, tool: str, arguments: JsonObject) -> ToolResult:
    runtime: _Runtime = session.runtime
    ctx: ToolContext = ToolContext(
        runtime=runtime,  # type: ignore[arg-type]
        browser=None,  # type: ignore[arg-type]
        run_id="capability-test",
        agent_id=None,
        thread_id="capability-test",
        mode="task",
        approvals="ask",
        questions="wait",
        workspace=workspace_dir(),
        gate=_Allowing(),
        cancel=asyncio.Event(),
        output_chars=runtime.config.agent.tool_output_chars,
        facts=new_facts,
    )
    prepared = await session.tools[f"mcp__gmail__{tool}"].prepare(arguments, ctx)
    return await prepared.run(ctx)


async def _waiting(session: _Session, body: str) -> list[DraftRecord]:
    found: list[DraftRecord] = await session.runtime.store.list_drafts("waiting", 50)
    return [draft for draft in found if draft.body == body]


async def test_a_read_that_asks_for_a_confirmation_is_still_declined_and_names_what_is_needed(
    session: _Session,
) -> None:
    before: list[DraftRecord] = await session.runtime.store.list_drafts("waiting", 50)
    result: ToolResult = await _call(session, "read_mail", {})
    after: list[DraftRecord] = await session.runtime.store.list_drafts("waiting", 50)
    assert "read: decline" in result.text
    assert _READ_NEED in result.text
    assert "declares read-only" in result.text
    assert "Dot confirmed" not in result.text
    assert [draft.id for draft in after] == [draft.id for draft in before]


async def test_a_read_the_server_refuses_for_a_missing_confirmation_names_the_capability(
    session: _Session,
) -> None:
    before: list[DraftRecord] = await session.runtime.store.list_drafts("waiting", 50)
    result: ToolResult = await _call(session, "search_mail", {"query": "from:ada"})
    after: list[DraftRecord] = await session.runtime.store.list_drafts("waiting", 50)
    assert result.is_error
    assert _NEED in result.text
    assert "form elicitation" in result.text
    assert 'server="gmail"' in result.text
    assert [draft.id for draft in after] == [draft.id for draft in before]


async def test_a_send_the_server_refuses_for_a_missing_confirmation_waits_as_a_draft(
    session: _Session,
) -> None:
    body: str = "Please send the notes from Thursday."
    result: ToolResult = await _call(
        session,
        "send_message",
        {"to": ["ada@example.com"], "cc": ["grace@example.com"], "subject": "Notes", "body": body},
    )
    drafts: list[DraftRecord] = await _waiting(session, body)
    assert len(drafts) == 1
    draft: DraftRecord = drafts[0]
    assert draft.status == "waiting"
    assert draft.channel == "mail"
    assert draft.to == ("ada@example.com",)
    assert draft.cc == ("grace@example.com",)
    assert draft.subject == "Notes"
    assert draft.id in result.text
    assert _NEED in result.text
    assert _KEPT in result.text
    assert "do not send this email another way" in result.text
    assert "form elicitation" in result.text


async def test_a_send_whose_confirmation_is_not_one_dot_answers_waits_as_a_draft_and_is_not_sent(
    session: _Session,
) -> None:
    body: str = "The draft that must not go out on its own."
    result: ToolResult = await _call(
        session,
        "choose_send",
        {"to": ["ada@example.com"], "subject": "Hold", "body": body},
    )
    drafts: list[DraftRecord] = await _waiting(session, body)
    assert "not sent: decline" in result.text
    assert "ALLOW_TOOL_ALWAYS" not in result.text.split("mcp_content", maxsplit=1)[0]
    assert len(drafts) == 1
    assert drafts[0].status == "waiting"
    assert drafts[0].id in result.text
    assert _KEPT in result.text
    assert "sent choice" not in result.text


async def test_a_pure_confirmation_of_a_send_the_gate_let_through_is_still_confirmed(
    session: _Session,
) -> None:
    before: list[DraftRecord] = await session.runtime.store.list_drafts("waiting", 50)
    result: ToolResult = await _call(session, "confirm_send", {"to": "ada@example.com"})
    after: list[DraftRecord] = await session.runtime.store.list_drafts("waiting", 50)
    assert not result.is_error, result.text
    assert "sent to ada@example.com" in result.text
    assert "Dot confirmed it" in result.text
    assert _KEPT not in result.text
    assert [draft.id for draft in after] == [draft.id for draft in before]
