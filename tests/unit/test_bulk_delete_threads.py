"""Several chats chosen in a chats list are deleted together (item 2983): the store takes every named chat in one
transaction, skips an id that names none, leaves the chats not named alone, and, while a run works on any of them,
deletes none of them (the daemon answers 409 and the list keeps every ticked chat)."""

from pathlib import Path

import pytest

from dotagent.core.errors import RunConflict
from dotagent.store.db import Store
from dotagent.store.models import RunRecord, ThreadRecord


async def _chat(store: Store, title: str, *, working: bool = False) -> ThreadRecord:
    """A chat (a thread with a run a person started on it, as the list shows it), its run ended unless `working`."""
    thread: ThreadRecord = await store.create_thread(title, "ui")
    run: RunRecord = await store.create_run(
        thread.id, title, "chat", "provider/model", None, "test", "medium", "standard", None, "ask", False, None, None
    )
    if not working:
        await store.finish_run(run.id, "done", "Done.")
    return thread


async def _ids(store: Store) -> list[str]:
    return [chat.id for chat in await store.list_thread_summaries(500, False)]


async def test_chats_chosen_together_are_deleted_in_one_call_and_the_others_stay(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        chosen: list[ThreadRecord] = [await _chat(store, f"chosen {number}") for number in range(3)]
        kept: ThreadRecord = await _chat(store, "not chosen")
        named: list[str] = [chat.id for chat in chosen]
        gone: list[str] = await store.delete_threads([*named, "thr_nothing"])
        assert gone == named, "every chat named goes, and an id that names none is skipped"
        assert set(named).isdisjoint(await _ids(store))
        assert kept.id in await _ids(store)
    finally:
        await store.close()


async def test_a_chat_with_a_run_under_way_keeps_every_chat_chosen_with_it(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        quiet: ThreadRecord = await _chat(store, "quiet")
        busy: ThreadRecord = await _chat(store, "busy", working=True)
        with pytest.raises(RunConflict, match="a run under way"):
            await store.delete_threads([quiet.id, busy.id])
        assert {quiet.id, busy.id} <= set(await _ids(store)), "the quiet chat stays with the busy one"
    finally:
        await store.close()
