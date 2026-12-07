"""The notes a run starts with fit ``[memory] inject_tokens`` itself (item 2729): no share of a model's window cuts the
budget any more, as every model has the one context. Chat runs through the real loop on the scripted model, with three
notes of one length found by their words: a budget of exactly their tokens hands all three, one token less hands two.
No model is called and no embedding service is reached.
"""

import asyncio
from collections.abc import AsyncIterator
from dataclasses import replace
from pathlib import Path

import pytest
import pytest_asyncio

from dotagent.agent.manager import RunManager
from dotagent.config import MemoryConfig, load_config
from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.memory.service import SavedMemory, note_tokens, save_memory
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.store.models import EventRecord, RunRecord

pytestmark = pytest.mark.asyncio(loop_scope="module")

_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_GOAL: str = "Write the weekly report"
# Three notes of the same length, so that any two of them take the same tokens.
_NOTES: tuple[str, ...] = (
    "The weekly report goes into the reports folder A.",
    "The weekly report goes into the reports folder B.",
    "The weekly report goes into the reports folder C.",
)
_RUN_WAIT_S: float = 60.0


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[Runtime]:
    """A throw-away home where every model role is the scripted one and notes are found by their words."""
    home: Path = tmp_path_factory.mktemp("home")
    roles: str = "".join(f'{role} = "{SCRIPTED_MODEL}"\n' for role in ("main", "fast", "review", "vision"))
    (home / "config.toml").write_text(
        f"[browser]\nheadless = true\n\n[models]\n{roles}\n[memory]\nembed_enabled = false\n\n"
        '[skills]\nelsewhere = false\n\n[providers.ollama]\nbase_url = "http://127.0.0.1:9"\n',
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


async def _handed(runtime: Runtime, inject_tokens: int) -> int:
    """How many notes a new chat's run is handed at its start when ``[memory] inject_tokens`` is ``inject_tokens``."""
    memory: MemoryConfig = runtime.config.memory.model_copy(update={"inject_tokens": inject_tokens})
    manager: RunManager = RunManager(replace(runtime, config=runtime.config.model_copy(update={"memory": memory})))
    try:
        run: RunRecord = await manager.start(
            _GOAL, "chat", SCRIPTED_MODEL, None, "ui", None, None, "standard", None, "yolo", None, ()
        )
        async with asyncio.timeout(_RUN_WAIT_S):
            ended: RunRecord = await manager.wait(run.id)
    finally:
        await manager.shutdown()
    assert ended.status == "done", ended.result
    events: list[EventRecord] = await runtime.store.events_of_kind(run.id, "memories", 5)
    assert len(events) == 1, events
    ids: object = events[0].data["ids"]
    assert isinstance(ids, list)
    return len(ids)


async def test_the_notes_a_run_starts_with_fit_inject_tokens_itself(runtime: Runtime) -> None:
    saved: list[SavedMemory] = [await save_memory(runtime.memory, note, (), None, None, None, False) for note in _NOTES]
    tokens: int = sum(note_tokens(one.record) for one in saved)
    assert len({note_tokens(one.record) for one in saved}) == 1
    await runtime.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, [ScriptedTurn(text="Done.", calls=())] * 4))
    assert await _handed(runtime, tokens) == 3
    assert await _handed(runtime, tokens - 1) == 2
