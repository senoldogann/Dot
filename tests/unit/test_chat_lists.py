"""The one projection every list of chats reads (``Store.list_thread_summaries``, item 2464): a code review's or a
helper's chat is left out before the limit, but while it waits on the owner; a lane stays out as before."""

from pathlib import Path

import pytest

from dotagent.store.db import Store
from dotagent.store.models import ApprovalRecord, RunRecord, ThreadRecord, ThreadSummary

pytestmark = pytest.mark.asyncio

_MODEL: str = "ollama:none"


async def _chat(store: Store, title: str, source: str) -> tuple[ThreadRecord, RunRecord]:
    thread: ThreadRecord = await store.create_thread(title, source)
    run: RunRecord = await store.create_run(
        thread.id, title, "task", _MODEL, None, source, "medium", "standard", None, "ask", False, None, None
    )
    await store.finish_run(run.id, "done", "Done.")
    return thread, run


async def _ids(store: Store, limit: int) -> list[str]:
    rows: list[ThreadSummary] = await store.list_thread_summaries(limit, False)
    return [row.id for row in rows]


async def test_the_machine_chats_leave_the_list_before_its_limit_and_come_back_while_they_ask(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        mine, _ = await _chat(store, "Plan the garden", "ui")
        review, review_run = await _chat(store, "Review the branch", "review")
        helper, helper_run = await _chat(store, "Read the docs", "delegate")
        lane: ThreadRecord | None = await store.create_lane(mine.id, "A side task", 3)
        assert lane is not None
        await store.create_run(
            lane.id, "Side", "task", _MODEL, None, "ui", "medium", "standard", None, "ask", False, None, None
        )
        assert await _ids(store, 1) == [mine.id]
        # A helper run started from the review chat, in the helper's chat, asks: the ask is counted in both chats, as
        # ``Store.ask_counts`` counts it, and both are listed while it waits.
        child: RunRecord = await store.create_run(
            helper.id,
            "Child",
            "task",
            _MODEL,
            review_run.id,
            "delegate",
            "medium",
            "standard",
            None,
            "ask",
            False,
            None,
            None,
        )
        ask: ApprovalRecord = await store.create_approval(child.id, "shell", "git push", "high", {})
        assert set(await _ids(store, 10)) == {mine.id, review.id, helper.id}
        await store.decide_approval(ask.id, "denied", "user", "")
        left: ApprovalRecord = await store.create_left_approval(helper_run.id, "ask", "Which docs?", "question", {})
        assert set(await _ids(store, 10)) == {mine.id, helper.id}
        await store.decide_approval(left.id, "denied", "user", "")
        assert await _ids(store, 10) == [mine.id]
    finally:
        await store.close()
