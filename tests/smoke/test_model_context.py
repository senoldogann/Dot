"""Small model windows are handled by the real loop with scripted providers."""

import asyncio
from collections.abc import Sequence

import pytest

from dotagent.agent.compact import estimate_tokens
from dotagent.agent.manager import RunManager
from dotagent.config import AppConfig, load_default_config
from dotagent.core.errors import ProviderHttpError
from dotagent.evals import EVAL_SOURCE
from dotagent.evals.runner import eval_config, eval_environment, scratch_home
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedTurn
from dotagent.llm.types import ChatRequest, DeltaSink, Message, ModelReply, assistant_message, user_message
from dotagent.runtime import Runtime, close_runtime, open_runtime
from dotagent.store.models import EventRecord, RunRecord, ThreadRecord

_GOAL: str = "Say hello to the current chat."
_WINDOW: int = 24_000
_SUMMARY: str = (
    "GOAL: Discuss the archive.\nDONE: Read its contents.\nSTATE: Ready.\nDECISIONS: Keep the newest lines.\n"
    "PROBLEMS: None.\nNEXT: Answer the latest request."
)
_OVERFLOW: ProviderHttpError = ProviderHttpError(
    "provider answered HTTP 400: input too large",
    400,
    {"response_body": '{"error":{"code":"context_length_exceeded"}}'},
)


class SmallWindow(ScriptedProvider):
    """Observe the main call's estimated input, or reject its first calls with a typed context error."""

    def __init__(self, provider: str, failures: int, rejection: ProviderHttpError = _OVERFLOW) -> None:
        super().__init__(provider, [ScriptedTurn(text="Hello.", calls=())])
        self.failures: int = failures
        self.rejection: ProviderHttpError = rejection
        self.requests: list[ChatRequest] = []

    async def complete(self, request: ChatRequest, sink: DeltaSink) -> ModelReply:
        if request.session_key and request.session_key.endswith(":summary"):
            return await ScriptedProvider(self.name, [ScriptedTurn(text=_SUMMARY, calls=())]).complete(request, sink)
        self.requests.append(request)
        if len(self.requests) <= self.failures:
            raise self.rejection
        return await super().complete(request, sink)


async def _run(provider: SmallWindow) -> tuple[RunRecord, Sequence[EventRecord]]:
    model: str = f"{provider.name}:scripted"
    config: AppConfig = eval_config(load_default_config())
    config = config.model_copy(
        update={
            "models": config.models.model_copy(update={"main": model}),
            "providers": config.providers.model_copy(
                update={"ollama": config.providers.ollama.model_copy(update={"num_ctx": _WINDOW})}
            ),
        }
    )
    with scratch_home() as home, eval_environment(home, {}):
        runtime: Runtime = await open_runtime(config, {})
        try:
            await runtime.router.register(provider.name, provider)
            manager: RunManager = RunManager(runtime)
            try:
                thread: ThreadRecord = await runtime.store.create_thread("Long chat", EVAL_SOURCE)
                old: list[Message] = []
                for index in range(8):
                    old.extend(
                        (
                            user_message(f"Old turn {index}: " + "archive notes were filed. " * 900, ()),
                            assistant_message("I have read those notes.", None, ()),
                        )
                    )
                await runtime.store.append_messages(thread.id, old)
                run: RunRecord = await manager.start(
                    _GOAL, "chat", model, thread.id, EVAL_SOURCE, None, None, "standard", None, "ask", False, ()
                )
                async with asyncio.timeout(30):
                    finished: RunRecord = await manager.wait(run.id)
                events: Sequence[EventRecord] = await runtime.store.list_events(run.id, 0, 1000)
                return finished, events
            finally:
                await manager.shutdown()
        finally:
            await close_runtime(runtime)


async def test_an_ollama_run_compacts_before_sending_a_prompt_larger_than_num_ctx() -> None:
    provider = SmallWindow("ollama", failures=0)
    run, events = await _run(provider)
    assert run.status == "done", run.result
    assert len(provider.requests) == 1
    request: ChatRequest = provider.requests[0]
    assert estimate_tokens(request.messages, request.tools) < _WINDOW
    assert any(event.kind == "compacted" for event in events)
    assert any(_GOAL in message.content for message in request.messages)


@pytest.mark.parametrize("failures", [1, 2])
async def test_an_unknown_window_overflow_compacts_and_retries_only_once(failures: int) -> None:
    provider = SmallWindow("anthropic", failures=failures)
    run, events = await _run(provider)
    assert run.status == ("done" if failures == 1 else "failed"), run.result
    assert len(provider.requests) == 2
    rejected, retried = provider.requests
    assert estimate_tokens(retried.messages, retried.tools) < estimate_tokens(rejected.messages, rejected.tools)
    assert any(_GOAL in message.content for message in retried.messages)
    assert sum(event.kind == "compacted" for event in events) == 1


async def test_an_unrelated_bad_request_does_not_compact_or_retry() -> None:
    rejection = ProviderHttpError("provider answered HTTP 400: invalid tool schema", 400, {})
    provider = SmallWindow("anthropic", failures=1, rejection=rejection)
    run, events = await _run(provider)
    assert run.status == "failed"
    assert "invalid tool schema" in run.result
    assert len(provider.requests) == 1
    assert not any(event.kind == "compacted" for event in events)
