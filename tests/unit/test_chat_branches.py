"""A chat started from a finished answer (item 2864): ``POST /api/threads/{id}/branch``, which ``Store.branch_thread``
serves. The new chat holds the source's turns up to and including the answer and the history to read up to there; the
source stays as it was; the same key makes one chat; what the copied turns read marks the new chat, and what came after
the answer does not; no ask and no queued message is copied; a chat deleted takes what it kept with it."""

from pathlib import Path
from types import SimpleNamespace
from typing import cast

import httpx
import pytest
from fastapi import FastAPI

from dotagent.core.errors import InvalidValueError, NotFoundError, RunConflict
from dotagent.core.types import JsonObject
from dotagent.events import EventBus
from dotagent.llm.types import assistant_message, user_message
from dotagent.server.context import ServerContext
from dotagent.server.routes_branch import branch_router
from dotagent.store.db import Store
from dotagent.store.models import NO_PICKS, BranchedChat, RunRecord, ThreadRecord

pytestmark = pytest.mark.asyncio

_KEY: str = "branch-key-0000-0001"
_OTHER_KEY: str = "branch-key-0000-0002"


async def _turn(store: Store, thread: ThreadRecord, goal: str, answer: str) -> RunRecord:
    """A finished turn: the run, then the words it said, as a run stores them."""
    run: RunRecord = await store.create_run(
        thread.id, goal, "task", "ollama:none", None, "ui", "medium", "standard", None, "ask", False, None, None
    )
    await store.append_messages(thread.id, [user_message(goal, ()), assistant_message(answer, None, ())])
    await store.finish_run(run.id, "done", answer)
    return await store.get_run(run.id)


async def _chat(store: Store) -> tuple[ThreadRecord, list[RunRecord]]:
    thread: ThreadRecord = await store.create_thread("Plan the garden", "ui")
    goals: list[tuple[str, str]] = [("In shade?", "Ferns."), ("In clay?", "Daylilies."), ("In sand?", "Lavender.")]
    return thread, [await _turn(store, thread, goal, answer) for goal, answer in goals]


async def _said(store: Store, thread_id: str) -> list[str]:
    return [message.content for message in await store.load_messages(thread_id, 0)]


async def _held(store: Store, thread_id: str) -> tuple[list[tuple[str, str, str]], list[str], int]:
    """What a branch must leave alone in its source: its runs, its history and its events."""
    runs: list[RunRecord] = await store.list_runs(100, thread_id)
    events: int = sum([len(await store.list_events(run.id, 0, 100)) for run in runs])
    return [(run.id, run.goal, run.result) for run in runs], await _said(store, thread_id), events


async def test_the_chat_up_to_the_answer_is_copied_and_the_source_is_left_alone(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        source, runs = await _chat(store)
        before = await _held(store, source.id)
        made: BranchedChat = await store.branch_thread(source.id, runs[1].id, _KEY, "ui")
        assert made.created and made.runs == 2 and made.thread_id != source.id and made.title == source.title
        copies: list[RunRecord] = list(reversed(await store.list_runs(100, made.thread_id)))
        assert made.run_id == copies[-1].id != runs[1].id
        assert [(run.goal, run.result, run.status) for run in copies] == [
            ("In shade?", "Ferns.", "done"),
            ("In clay?", "Daylilies.", "done"),
        ]
        # Runs of their own, at no cost, no helper's, each still in its place in the copied history.
        assert not {run.id for run in copies} & {run.id for run in runs}
        assert all(run.steps == 0 and run.input_tokens == 0 and run.parent_run_id is None for run in copies)
        assert all(run.rewindable for run in copies)
        assert await _said(store, made.thread_id) == ["In shade?", "Ferns.", "In clay?", "Daylilies."]
        origin = await store.branch_origin(made.thread_id)
        assert origin is not None and (origin.thread_id, origin.run_id) == (source.id, runs[1].id)
        assert await store.branch_origin(source.id) is None
        # The whole chat, from its last answer; a run goes on in a copy only, and the source is as it was.
        whole: BranchedChat = await store.branch_thread(source.id, runs[2].id, _OTHER_KEY, "ui")
        assert whole.runs == 3 and len(await _said(store, whole.thread_id)) == 6
        await _turn(store, await store.get_thread(made.thread_id), "In wet ground?", "Irises.")
        assert (await _said(store, made.thread_id))[-2:] == ["In wet ground?", "Irises."]
        assert await _held(store, source.id) == before
    finally:
        await store.close()


async def test_the_same_key_makes_one_chat_through_the_route(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        source, runs = await _chat(store)
        ctx = cast(ServerContext, SimpleNamespace(runtime=SimpleNamespace(bus=EventBus(store), store=store)))
        app = FastAPI()
        app.include_router(branch_router(ctx))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://dot.test") as http:
            url: str = f"/api/threads/{source.id}/branch"
            body: dict[str, str] = {"run_id": runs[0].id, "key": _KEY}
            first, again = await http.post(url, json=body), await http.post(url, json=body)
            other = await http.post(url, json={**body, "key": _OTHER_KEY})
            short = await http.post(url, json={**body, "key": "short"})
            origin = await http.get(f"/api/threads/{first.json()['thread_id']}/branched-from")
            none = await http.get(f"/api/threads/{source.id}/branched-from")
        assert (first.status_code, again.status_code, other.status_code, short.status_code) == (201, 200, 201, 422)
        assert first.json()["created"] is True and again.json()["created"] is False and again.json()["runs"] == 1
        assert first.json()["thread_id"] == again.json()["thread_id"] != other.json()["thread_id"]
        assert first.json()["run_id"] == again.json()["run_id"]
        assert origin.json() == {"thread_id": source.id, "title": "Plan the garden", "run_id": runs[0].id}
        assert none.status_code == 200 and none.json() is None
        chats: set[str] = {thread.id for thread in await store.list_threads(100)}
        assert chats == {source.id, first.json()["thread_id"], other.json()["thread_id"]}
        # A call that finds the chat it made deleted makes it anew.
        await store.delete_threads([first.json()["thread_id"]])
        assert (await store.branch_thread(source.id, runs[0].id, _KEY, "ui")).created
    finally:
        await store.close()


async def test_what_the_copied_turns_read_marks_the_new_chat_and_what_came_after_does_not(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        source, runs = await _chat(store)
        # The third turn read a page third parties wrote; the two copied from before it read nothing.
        await store.add_event(runs[2].id, "tool_result", {"tainted": True})
        before_it: BranchedChat = await store.branch_thread(source.id, runs[1].id, _KEY, "ui")
        assert not await store.chat_ever_tainted(before_it.thread_id)
        # Now the first turn did: the copy holds its words, marked, and a message of the owner's clears the binding.
        await store.add_event(runs[0].id, "tool_result", {"tainted": True})
        carried: BranchedChat = await store.branch_thread(source.id, runs[1].id, _OTHER_KEY, "ui")
        assert await store.chat_ever_tainted(carried.thread_id) and await store.thread_tainted(carried.thread_id)
        await store.clear_thread_taint(carried.thread_id)
        assert await store.chat_ever_tainted(carried.thread_id) and not await store.thread_tainted(carried.thread_id)
        # A mark the source kept of a deleted chat's words goes on to its copies.
        marked, marked_runs = await _chat(store)
        await store.keep_copied_marks(marked.id, True)
        from_marked: BranchedChat = await store.branch_thread(marked.id, marked_runs[0].id, _KEY, "ui")
        assert await store.thread_tainted(from_marked.thread_id)
    finally:
        await store.close()


async def test_no_ask_queued_message_or_step_is_copied_but_what_the_owner_sent_into_a_turn_is(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        source, runs = await _chat(store)
        files: JsonObject = {"files": [{"id": "att_1", "name": "plan.pdf"}]}
        await store.add_event(runs[0].id, "attachments", files)
        await store.add_event(runs[0].id, "steer", {"text": "Mind the dog.", "vouches": True})
        await store.add_event(runs[0].id, "tool_call", {"tool": "read_file"})
        await store.create_approval(runs[1].id, "shell", "rm -rf x", "high", {})
        await store.add_queued(
            source.id, "Later", (), "task", None, None, "standard", None, NO_PICKS, None, None, None, "ui"
        )
        made: BranchedChat = await store.branch_thread(source.id, runs[1].id, _KEY, "ui")
        assert await store.thread_asks(made.thread_id) == [] and await store.list_queued(made.thread_id) == []
        assert len(await store.thread_asks(source.id)) == 1 and len(await store.list_queued(source.id)) == 1
        copy: RunRecord = (await store.list_runs(100, made.thread_id))[-1]
        events = await store.list_events(copy.id, 0, 100)
        assert [event.kind for event in events] == ["attachments", "steer"] and events[0].data == files
    finally:
        await store.close()


async def test_a_history_written_anew_since_the_answer_is_copied_as_the_words_of_its_turns(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        source, runs = await _chat(store)
        await store.replace_messages(source.id, [user_message("A summary of the garden talk.", ())])
        made: BranchedChat = await store.branch_thread(source.id, runs[0].id, _KEY, "ui")
        assert await _said(store, made.thread_id) == ["In shade?", "Ferns."]
        assert not any(run.rewindable for run in await store.list_runs(100, made.thread_id))
        assert await _said(store, source.id) == ["A summary of the garden talk."]
    finally:
        await store.close()


async def test_only_a_finished_answer_of_a_chat_starts_one(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        source, runs = await _chat(store)
        other, other_runs = await _chat(store)
        lane: ThreadRecord | None = await store.create_lane(other.id, "A side task", 3)
        assert lane is not None
        chats: int = len(await store.list_threads(100))
        working: RunRecord = await store.create_run(
            source.id, "Still", "task", "ollama:none", None, "ui", "medium", "standard", None, "ask", False, None, None
        )
        with pytest.raises(RunConflict):
            await store.branch_thread(source.id, working.id, _KEY, "ui")
        await store.finish_run(working.id, "failed", "It broke.")
        for thread_id, run_id, error in [
            (source.id, working.id, InvalidValueError),
            (source.id, other_runs[0].id, NotFoundError),
            ("thr_none", runs[0].id, NotFoundError),
            (lane.id, runs[0].id, InvalidValueError),
        ]:
            with pytest.raises(error):
                await store.branch_thread(thread_id, run_id, _KEY, "ui")
        assert len(await store.list_threads(100)) == chats
    finally:
        await store.close()


async def test_deleting_the_source_leaves_the_copy_whole_and_deleting_the_copy_takes_what_it_kept(
    tmp_path: Path,
) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        source, runs = await _chat(store)
        made: BranchedChat = await store.branch_thread(source.id, runs[1].id, _KEY, "ui")
        await store.delete_threads([source.id])
        assert (await _said(store, made.thread_id))[:2] == ["In shade?", "Ferns."]
        assert await store.branch_origin(made.thread_id) is None
        await store.delete_threads([made.thread_id])
        assert await store.kv_get(f"branched_from:{made.thread_id}") is None
        assert await store.kv_get(f"branch_key:{source.id}:{runs[1].id}:{_KEY}") is None
    finally:
        await store.close()
