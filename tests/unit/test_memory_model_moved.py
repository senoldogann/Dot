"""A process still embedding with the model it started with after another took a new one (item 2641, HLP-02 of the
2026-11-19 code review).

The owner changes ``[memory] embed_model`` and runs ``dotx memory reindex`` while the daemon still runs the old model.
Before, the daemon kept saving vectors of the old model beside the new ones: of another size, every search by meaning
raised a ``StoreError`` and every run's start failed; of the same size, the two models' vectors were compared as one.
Now the stored vectors stay the new model's alone, and the old process finds and saves by words, as when the embedding
service is down, and says why.
"""

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from dotagent.config import AppConfig, load_config
from dotagent.core.errors import EmbeddingModelChangedError
from dotagent.memory.ranking import Vector
from dotagent.memory.service import (
    MemoryHit,
    MemoryIndex,
    SavedMemory,
    backfill,
    prompt_memories,
    recall,
    reindex,
    save_memory,
    sync_embedding_model,
)
from dotagent.store.db import Store

NOTE: str = "The user's dog Biscuit sleeps in the kitchen."
LATER: str = "Biscuit eats at seven in the evening."


class _Embedder:
    """A stand-in for an embedding model: ``model`` names it, and every vector has ``size`` numbers."""

    def __init__(self, model: str, size: int) -> None:
        self._model: str = model
        self._size: int = size

    @property
    def model(self) -> str:
        return self._model

    async def embed(self, texts: Sequence[str]) -> list[Vector]:
        return [(1.0, *([0.0] * (self._size - 1))) for _ in texts]

    async def aclose(self) -> None:
        return None


@asynccontextmanager
async def _store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[tuple[Store, AppConfig]]:
    monkeypatch.setenv("DOT_HOME", str(tmp_path))
    config: AppConfig = load_config(tmp_path / "config.toml")
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        yield store, config
    finally:
        await store.close()


async def _sizes(store: Store) -> list[int]:
    return sorted(len(vector) for _, vector in await store.all_memory_vectors())


async def test_the_daemon_on_the_old_model_keeps_and_compares_no_vector_once_another_process_took_a_new_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with _store(tmp_path, monkeypatch) as (store, config):
        daemon: MemoryIndex = MemoryIndex(store=store, embedder=_Embedder("old", 2), config=config.memory)
        await sync_embedding_model(daemon)
        await save_memory(daemon, NOTE, [], None, None, None, False)
        assert await _sizes(store) == [2]
        # dotx memory reindex with the new config: the CLI takes the new model and embeds every note with it.
        cli: MemoryIndex = MemoryIndex(store=store, embedder=_Embedder("new", 3), config=config.memory)
        await sync_embedding_model(cli)
        await reindex(cli)
        assert await _sizes(store) == [3]
        # The daemon still runs the old model: its save keeps the note and no vector of the old model.
        saved: SavedMemory = await save_memory(daemon, LATER, [], None, None, None, False)
        assert saved.created
        assert saved.similar == ()
        assert await _sizes(store) == [3]
        # Its search goes by words, not by an error of another dimension.
        hits: list[MemoryHit] = await recall(daemon, "Biscuit", 5)
        assert {hit.record.content for hit in hits} == {NOTE, LATER}
        assert all(hit.similarity is None for hit in hits)
        # A run's start hears why, and recalls by words (agent/loop.py's start_notes catches a provider's failure).
        with pytest.raises(EmbeddingModelChangedError) as moved:
            await prompt_memories(daemon, "Biscuit", 2000, None)
        assert moved.value.context == {"kept_model": "new", "process_model": "old"}
        # Nor does it embed the notes that have no vector, nor drop the new model's vectors to embed them again.
        with pytest.raises(EmbeddingModelChangedError):
            await backfill(daemon)
        with pytest.raises(EmbeddingModelChangedError):
            await reindex(daemon)
        assert await _sizes(store) == [3]
        # The new model's process embeds the note the daemon saved.
        assert await backfill(cli) == 1
        assert await _sizes(store) == [3, 3]


async def test_a_daemon_restarted_on_the_new_model_keeps_the_new_vectors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with _store(tmp_path, monkeypatch) as (store, config):
        cli: MemoryIndex = MemoryIndex(store=store, embedder=_Embedder("new", 3), config=config.memory)
        await sync_embedding_model(cli)
        await save_memory(cli, NOTE, [], None, None, None, False)
        restarted: MemoryIndex = MemoryIndex(store=store, embedder=_Embedder("new", 3), config=config.memory)
        await sync_embedding_model(restarted)
        hits: list[MemoryHit] = await recall(restarted, "Biscuit", 5)
    assert [hit.record.content for hit in hits] == [NOTE]
    assert hits[0].similarity is not None
