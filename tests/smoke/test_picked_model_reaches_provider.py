"""The model picked for a chat is the model its run calls (item 2169), traced from the picker's request to the adapter:
on Zen's free models (OpenCode's own agent), on the owner's Claude plan (Claude Code) and on a provider of an API key
(Anthropic). Each is picked as the web composer picks it (a new chat naming the model, then the chat's choices changed
and a follow-up that names none) and as the iPhone does (its new chat's body, its chat settings' ``PATCH`` with every
field and ``null`` for the daemon's, and its queued follow-up). Stand-ins answer for each: the whole-run agents'
adapters (``run_in_opencode``, ``run_in_claude_code``) and Anthropic's connector record the provider and the model they
were handed. Nothing leaves this Mac."""

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from secrets import token_hex

import httpx
import pytest

from dotagent.agent import manager as manager_module
from dotagent.agent.loop import AgentRun, RunEnd, RunOutcome
from dotagent.agent.manager import RunManager
from dotagent.config import AppConfig, load_default_config
from dotagent.core.types import JsonObject
from dotagent.evals.runner import SCRIPTED_MODEL, eval_config, eval_environment, scratch_home
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.llm.types import ChatRequest, DeltaSink, ModelReply
from dotagent.runtime import Runtime, close_runtime, open_runtime
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.store.models import RunRecord
from dotagent.tools.meta import FINISH_TOOL
from dotagent.tools.shell import read_login_env

pytestmark = pytest.mark.asyncio

TOKEN: str = "picked-model-test-token"
FREE: str = "opencode:big-pickle"
PLAN: str = "claude_code:sonnet"
KEYED: str = "anthropic:claude-haiku-5-5"
PICKED: tuple[str, ...] = (FREE, PLAN, KEYED)
_STAND_IN_KEY: str = "stand-in-key-of-the-test"
_TIME_LIMIT_S: float = 60.0
# Every call of a run (its steps, and Dot's own side calls on the review model) takes a turn.
_TURNS: int = 200


def _finish() -> ScriptedTurn:
    return ScriptedTurn(
        text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "Done.", "success": True}),)
    )


class RecordingProvider(ScriptedProvider):
    """A provider's stand-in that records the model of each call it is handed."""

    def __init__(self, name: str, turns: list[ScriptedTurn], calls: list[str]) -> None:
        super().__init__(name, turns)
        self._calls: list[str] = calls

    async def complete(self, request: ChatRequest, sink: DeltaSink) -> ModelReply:
        self._calls.append(f"{self.name}:{request.model}")
        return await super().complete(request, sink)


def _whole_run_stand_in(calls: list[str]) -> Callable[[AgentRun], Awaitable[RunEnd]]:
    """An adapter of a whole-run agent: records the model the run hands it and ends the run done."""

    async def adapter(agent: AgentRun) -> RunEnd:
        calls.append(parse_model_ref(agent.run.model).label)
        return RunEnd(outcome=RunOutcome(status="done", result="Done.", needs=""), lessons=None)

    return adapter


@asynccontextmanager
async def _daemon(
    monkeypatch: pytest.MonkeyPatch, calls: list[str]
) -> AsyncIterator[tuple[RunManager, httpx.AsyncClient]]:
    config: AppConfig = eval_config(load_default_config())
    config = config.model_copy(
        update={"models": config.models.model_copy(update={"main": SCRIPTED_MODEL, "review": SCRIPTED_MODEL})}
    )
    login_env: dict[str, str] = await read_login_env(config.shell.login_env_timeout_s, ())
    monkeypatch.setattr(manager_module, "run_in_opencode", _whole_run_stand_in(calls))
    monkeypatch.setattr(manager_module, "run_in_claude_code", _whole_run_stand_in(calls))
    with scratch_home() as home, eval_environment(home, {config.providers.anthropic.api_key_env: _STAND_IN_KEY}):
        runtime: Runtime = await open_runtime(config, login_env)
        manager: RunManager = RunManager(runtime)
        await runtime.router.register("ollama", RecordingProvider("ollama", [_finish()] * _TURNS, calls))
        await runtime.router.register("anthropic", RecordingProvider("anthropic", [_finish()] * _TURNS, calls))
        # The whole-run providers answer what a pick asks of them (the model's facts); their runs go to the adapters.
        await runtime.router.register("opencode", ScriptedProvider("opencode", []))
        await runtime.router.register("claude_code", ScriptedProvider("claude_code", []))
        context: ServerContext = ServerContext(
            runtime=runtime,
            manager=manager,
            scheduler=None,
            token=TOKEN,
            host="127.0.0.1",
            port=8765,
            started_at=time.time(),
            stopping=asyncio.Event(),
        )
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=create_app(context)),
                base_url="http://127.0.0.1:8765",
                headers={"Authorization": f"Bearer {TOKEN}"},
            ) as client:
                yield manager, client
        finally:
            await manager.shutdown()
            await close_runtime(runtime)


async def _ended(manager: RunManager, run_id: str) -> RunRecord:
    async with asyncio.timeout(_TIME_LIMIT_S):
        return await manager.wait(run_id)


async def _newest(manager: RunManager, client: httpx.AsyncClient, thread_id: str, after: str) -> RunRecord:
    """The chat's run started after ``after``, once it ended."""
    async with asyncio.timeout(_TIME_LIMIT_S):
        while True:
            runs: httpx.Response = await client.get("/api/runs", params={"thread_id": thread_id, "limit": 1})
            assert runs.status_code == 200, runs.text
            newest: list[JsonObject] = runs.json()
            if newest and newest[0]["id"] != after:
                return await _ended(manager, str(newest[0]["id"]))
            await asyncio.sleep(0.05)


def _called(run: RunRecord, model: str, calls: list[str]) -> None:
    """The run is recorded on ``model``, ended done, and its adapter was handed ``model``; no other picked model was
    called meanwhile (Dot's own side calls go to the review model, the scripted one)."""
    assert (run.model, run.status) == (model, "done"), run
    assert model in calls, (model, calls)
    assert set(calls) <= {model, SCRIPTED_MODEL}, (model, calls)


def _choices(model: str | None) -> JsonObject:
    """A chat's choices as both pickers send them: every field, ``null`` for the daemon's."""
    return {"mode": "auto", "model": model, "effort": None, "speed": "standard", "approvals": None, "goal_mode": None}


async def test_the_web_composers_pick_is_the_model_the_run_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    async with _daemon(monkeypatch, calls) as (manager, client):
        for model in PICKED:
            # A new chat started on the model picked before its first message.
            before: int = len(calls)
            started: httpx.Response = await client.post(
                "/api/runs", json={"goal": "Say hello.", "mode": "auto", "model": model}
            )
            assert started.status_code == 201, started.text
            first: RunRecord = await _ended(manager, started.json()["id"])
            _called(first, model, calls[before:])
            # The chat moved to the default model in its settings, then back to the pick; a follow-up names none.
            for kept in (SCRIPTED_MODEL, model):
                changed: httpx.Response = await client.patch(
                    f"/api/threads/{first.thread_id}", json={"choices": _choices(kept)}
                )
                assert changed.status_code == 204, changed.text
                before = len(calls)
                follow: httpx.Response = await client.post(
                    "/api/runs", json={"goal": "And again.", "thread_id": first.thread_id}
                )
                assert follow.status_code == 201, follow.text
                run: RunRecord = await _ended(manager, follow.json()["id"])
                _called(run, kept, calls[before:])


async def test_the_phones_pick_is_the_model_the_run_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    async with _daemon(monkeypatch, calls) as (manager, client):
        for model in PICKED:
            # DotNext's new chat (`NewChatMessage`): its `nil`s left out, the model it picked named.
            before: int = len(calls)
            started: httpx.Response = await client.post(
                "/api/runs",
                json={
                    "goal": "Say hello.",
                    "key": f"phone-new-{token_hex(8)}",
                    "attachments": [],
                    "mode": "auto",
                    "standing": False,
                    "model": model,
                    "speed": "standard",
                    "plan_first": False,
                },
            )
            assert started.status_code == 201, started.text
            first: RunRecord = await _ended(manager, started.json()["id"])
            _called(first, model, calls[before:])
            # Its chat settings (`ChatChoices`, every field written), then a follow-up as the phone queues it.
            last: str = first.id
            for kept in (SCRIPTED_MODEL, model):
                changed: httpx.Response = await client.patch(
                    f"/api/threads/{first.thread_id}", json={"choices": _choices(kept)}
                )
                assert changed.status_code == 204, changed.text
                before = len(calls)
                queued: httpx.Response = await client.post(
                    f"/api/threads/{first.thread_id}/queue",
                    json={"text": "And again.", "key": f"phone-follow-up-{token_hex(8)}"},
                )
                assert queued.status_code == 201, queued.text
                run: RunRecord = await _newest(manager, client, first.thread_id, last)
                last = run.id
                _called(run, kept, calls[before:])
