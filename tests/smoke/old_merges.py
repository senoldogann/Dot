"""A merged note as an earlier Dot made it (item 584), for the tests of what the store still holds of those merges.

Nothing in Dot merges notes any more (item 2726), but a store that Dot filled before that keeps the notes it merged:
the merged note with ``merged_from``, and each source resting beside it with ``merged_into``. The Memory page and
``dotx memory`` still show them and take a merge back, so their tests need the rows. This writes them as the removed
merge wrote them, in one transaction, with the store's own statements."""

from collections.abc import Sequence

import aiosqlite

from dotagent.core.ids import new_id
from dotagent.core.text import fold_search
from dotagent.store.db import _MERGED_SOURCES, Store, _memory, _merged_source
from dotagent.store.models import MemoryRecord


async def old_merge(store: Store, source_ids: Sequence[str], keep_id: str, rest_tag: str, when: float) -> MemoryRecord:
    """The notes ``source_ids`` merged into one new note that has the words, kind and vector of ``keep_id``, and each
    source resting (its ``rest_tag`` and ``rested_at``) with ``merged_into`` naming the new note."""

    async def statements() -> MemoryRecord:
        sources: list[MemoryRecord] = []
        for identifier in source_ids:
            row: aiosqlite.Row | None = await store._one("SELECT * FROM memories WHERE id = ?", (identifier,))
            assert row is not None
            sources.append(_memory(row))
        kept: MemoryRecord = next(note for note in sources if note.id == keep_id)
        ordered: list[MemoryRecord] = [kept, *(note for note in sources if note.id != keep_id)]
        tags: tuple[str, ...] = tuple(dict.fromkeys(tag for note in ordered for tag in note.tags))
        used: list[float] = [note.last_used_at for note in ordered if note.last_used_at is not None]
        merged_id: str = new_id("mem")
        tag_text: str = ",".join(tags)
        await store._db.execute(
            "INSERT INTO memories(id, content, tags, created_at, updated_at, source_run, agent_id, expires_at,"
            " tainted, used_count, last_used_at, merged_from, origin, kind, kind_by)"
            " VALUES(?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?)",
            (
                merged_id,
                kept.content,
                tag_text,
                min(note.created_at for note in ordered),
                max(note.updated_at for note in ordered),
                kept.source_run,
                kept.agent_id,
                int(any(note.tainted for note in ordered)),
                sum(note.used_count for note in ordered),
                max(used) if used else None,
                _MERGED_SOURCES.dump_json(tuple(_merged_source(note) for note in ordered)).decode(),
                kept.origin,
                kept.kind,
                kept.kind_by,
            ),
        )
        await store._db.execute(
            "INSERT INTO memories_fts(id, content, tags) VALUES(?, ?, ?)",
            (merged_id, fold_search(kept.content), fold_search(tag_text)),
        )
        await store._db.execute(
            "INSERT INTO memory_vectors(id, dim, vec) SELECT ?, dim, vec FROM memory_vectors WHERE id = ?",
            (merged_id, keep_id),
        )
        for note in ordered:
            resting: str = ",".join((*note.tags, rest_tag))
            await store._db.execute(
                "UPDATE memories SET tags = ?, merged_into = ?, rested_at = ? WHERE id = ?",
                (resting, merged_id, when, note.id),
            )
            await store._db.execute("UPDATE memories_fts SET tags = ? WHERE id = ?", (fold_search(resting), note.id))
        return await store.get_memory(merged_id)

    return await store._unit(statements)
