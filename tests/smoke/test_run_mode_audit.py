"""The request and its reason survive into the stored run_queued event (item 2579)."""

import asyncio
import time

import httpx
import pytest

from dotagent.agent.manager import RunManager
from dotagent.config import load_default_config
from dotagent.evals.runner import SCRIPTED_MODEL, eval_config, eval_environment, scratch_home
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.runtime import Runtime, close_runtime, open_runtime
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.store.models import EventRecord, RunRecord

pytestmark = pytest.mark.asyncio


async def test_the_message_and_its_queued_follow_up_record_why_the_run_got_its_mode() -> None:
    token: str = "mode-audit-test-token"
    with scratch_home() as home, eval_environment(home, {}):
        runtime: Runtime = await open_runtime(eval_config(load_default_config()), {})
        manager: RunManager = RunManager(runtime)
        try:
            provider: str = parse_model_ref(SCRIPTED_MODEL).provider
            await runtime.router.register(
                provider, ScriptedProvider(provider, [ScriptedTurn(text="Done.", calls=())] * 2)
            )
            context: ServerContext = ServerContext(
                runtime, manager, None, token, "127.0.0.1", 8765, time.time(), asyncio.Event()
            )
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=create_app(context)),
                base_url="http://127.0.0.1:8765",
                headers={"Authorization": f"Bearer {token}"},
            ) as client:
                response: httpx.Response = await client.post(
                    "/api/runs",
                    json={"goal": "Don't change anything, just find the bug", "mode": "auto", "model": SCRIPTED_MODEL},
                )
                assert response.status_code == 201, response.text
                run: RunRecord = RunRecord.model_validate(response.json())
                async with asyncio.timeout(20):
                    await manager.wait(run.id)
                opened: EventRecord | None = await runtime.store.last_event(run.id, "run_queued")
                assert run.mode == "research" and opened is not None
                assert opened.data["mode_asked"] == "auto"
                assert opened.data["mode_reason"] == "only_looks"
                assert opened.data["mode_phrase"] == "Don't change anything"

                await runtime.store.hold_queue(run.thread_id)
                response = await client.post(f"/api/threads/{run.thread_id}/queue", json={"text": "Fix the typo"})
                assert response.status_code == 201, response.text
                assert len(await runtime.store.list_queued(run.thread_id)) == 1
                await manager.resume_queue(run.thread_id)
                [after] = await runtime.store.list_runs(1, run.thread_id)
                assert after.id != run.id and after.mode == "task"
                reopened: EventRecord | None = await runtime.store.last_event(after.id, "run_queued")
                assert reopened is not None
                assert reopened.data["mode_asked"] == "auto"
                assert reopened.data["mode_reason"] == "default_task"
                assert "mode_phrase" not in reopened.data
        finally:
            await manager.shutdown()
            await close_runtime(runtime)
