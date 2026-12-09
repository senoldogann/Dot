"""Meaning searches reuse compact vectors until a note or another connection changes them."""

import time
from pathlib import Path
from unittest.mock import patch

import pytest

from dotagent.store.db import Store
from dotagent.store.models import AwakeNotes


async def test_cached_vectors_follow_local_writes(tmp_path: Path) -> None:
    store = await Store.open(tmp_path / "dot.sqlite3", tmp_path / "images")
    try:
        assert list(await store.memory_vectors_for_search()) == []
        first = await store.add_memory("First note", (), None, None, (1.0, 0.0), False)
        cached = dict(await store.memory_vectors_for_search())
        assert tuple(cached[first.id]) == (1.0, 0.0)
        assert dict(await store.memory_vectors_for_search())[first.id] is cached[first.id]

        another = await store.add_memory("Another note", (), None, None, (0.0, 1.0), False)
        assert dict(await store.memory_vectors_for_search())[first.id] is cached[first.id]
        assert await store.delete_memory(another.id)

        # A failed write never leaves its uncommitted vector in a later search.
        with (
            patch.object(store._db, "commit", side_effect=RuntimeError("test commit failure")),
            pytest.raises(RuntimeError, match="test commit failure"),
        ):
            await store.set_memory_vector(first.id, (0.0, 1.0), first.content)
        assert tuple(dict(await store.memory_vectors_for_search())[first.id]) == (1.0, 0.0)

        await store.set_memory_vector(first.id, (0.0, 1.0), first.content)
        assert tuple(dict(await store.memory_vectors_for_search())[first.id]) == (0.0, 1.0)
        await store.update_memory_vouched(first.id, "Changed note", (), (1.0, 0.0), None)
        assert tuple(dict(await store.memory_vectors_for_search())[first.id]) == (1.0, 0.0)

        await store.trash_memory(first.id, time.time())
        assert list(await store.memory_vectors_for_search()) == []
        await store.restore_memory(first.id, "rest", time.time())
        assert tuple(dict(await store.memory_vectors_for_search())[first.id]) == (1.0, 0.0)
        assert await store.delete_memory(first.id)
        assert list(await store.memory_vectors_for_search()) == []

        await store.add_memory("Another note", (), None, None, (0.0, 1.0), False)
        assert len(list(await store.memory_vectors_for_search())) == 1
        await store.clear_memory_vectors()
        assert list(await store.memory_vectors_for_search()) == []
    finally:
        await store.close()


async def test_cached_vectors_respect_live_eligibility_and_other_connections(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = tmp_path / "dot.sqlite3"
    images = tmp_path / "images"
    store = await Store.open(database, images)
    other = await Store.open(database, images)
    try:
        local = await store.add_memory("Local note", (), None, None, (1.0, 0.0), False)
        expired, _ = await store.add_memory_once("Expiring note", (), None, None, (0.0, 1.0), 20.0, False)
        among = AwakeNotes(now=10.0, rest_tag="rest", scoped=True, agent_id=None)
        warm = dict(await store.memory_vectors_for_search(among))
        assert set(warm) == {local.id, expired.id}

        await store.set_memory_tags(local.id, ("rest",))
        assert set(dict(await store.memory_vectors_for_search(among))) == {expired.id}
        later = among.model_copy(update={"now": 30.0})
        assert list(await store.memory_vectors_for_search(later)) == []

        external = await other.add_memory("External note", (), None, None, (0.0, 1.0), False)
        await other.delete_memory(expired.id)
        fresh = dict(await store.memory_vectors_for_search(later))
        assert set(fresh) == {external.id}
        assert tuple(fresh[external.id]) == (0.0, 1.0)
        assert {identifier for identifier, _ in await store.memory_vectors_for_search()} == {local.id, external.id}

        # Commit between checking the vector cache's version and reading eligible ids. The lookup must not pair
        # the new eligibility rows with the old vectors.
        version = store._data_version
        changed = False

        async def change_after_version_read() -> int:
            nonlocal changed
            result = await version()
            if not changed:
                changed = True
                await other.set_memory_vector(external.id, (1.0, 0.0), external.content)
            return result

        monkeypatch.setattr(store, "_data_version", change_after_version_read)
        assert tuple(dict(await store.memory_vectors_for_search(later))[external.id]) == (1.0, 0.0)
    finally:
        await other.close()
        await store.close()
