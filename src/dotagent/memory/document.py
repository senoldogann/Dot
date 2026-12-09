"""One owner-facing projection of the notes, and the conservative nightly cleanup."""

from collections.abc import Sequence
from datetime import datetime
from typing import Literal

from dotagent.memory.service import JOURNAL_TAG, REFLECTION_SOURCE, REST_TAG, MemoryIndex
from dotagent.store.models import MemoryRecord

type MemorySection = Literal["facts", "preferences", "commitments"]

_COMMITMENT_TAGS: frozenset[str] = frozenset({"commitment", "commitments", "promise", "promises", "taahhüt", "söz"})
_CLEANUP_KINDS: frozenset[str] = frozenset({"fact", "people", "profile", "workflow"})
_CLEANED_KEY: str = "memory_document_tidy_day"
_DAY_S: float = 86_400.0
_NIGHT_LIMIT: int = 50


def memory_section(note: MemoryRecord) -> MemorySection:
    """Group existing notes by their declared tags and kind, without changing how Dot recalls them."""
    if not _COMMITMENT_TAGS.isdisjoint(tag.casefold() for tag in note.tags):
        return "commitments"
    if note.kind == "rule":
        return "preferences"
    return "facts"


def _may_tidy(note: MemoryRecord) -> bool:
    return (
        note.source_run is not None
        and note.source_run != REFLECTION_SOURCE
        and note.kind in _CLEANUP_KINDS
        and note.edited_by is None
        and note.pinned_at is None
        and note.proposed is None
        and note.subject is None
        and note.merged_into is None
        and not note.merged_from
        and note.replaced_by is None
        and not note.tainted
        and note.kind_by != "owner"
        and JOURNAL_TAG not in note.tags
        and memory_section(note) == "facts"
    )


def tidy_candidates(notes: Sequence[MemoryRecord], expiry_before: float) -> list[MemoryRecord]:
    """Keep the newest exact copy in the same scope and author. Never infer that two different words mean the same."""
    seen: set[tuple[str | None, str | None, str | None, str, tuple[str, ...]]] = set()
    discard: list[MemoryRecord] = []
    for note in notes:
        if not _may_tidy(note):
            continue
        if note.expires_at is not None:
            if note.expires_at < expiry_before:
                discard.append(note)
            continue
        if note.used_count != 0 or note.rested_at is not None or REST_TAG in note.tags:
            continue
        key = (note.agent_id, note.source_run, note.kind, note.content, tuple(sorted(note.tags)))
        if key in seen:
            discard.append(note)
        else:
            seen.add(key)
    return discard[:_NIGHT_LIMIT]


async def tidy_memory(index: MemoryIndex, now: float) -> int:
    """Once per local day when the daemon's maintenance runs, with no model or permanent deletion."""
    day = datetime.fromtimestamp(now).date().isoformat()
    cutoff = now - index.config.forget_after_days * _DAY_S
    return await index.store.tidy_memory_once(_CLEANED_KEY, day, now, lambda notes: tidy_candidates(notes, cutoff))
