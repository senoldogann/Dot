"""The one projection every list of chats reads (``Store.list_thread_summaries``, items 2465 and 2464): a hidden chat is
listed with its flag and nothing else changes; a code review's or a helper's chat is left out before the limit, but
while it waits on the owner; a lane stays out as before; a hidden agent keeps its record, flagged."""

from pathlib import Path

import pytest

from dotagent.store.db import Store
from dotagent.store.models import AgentRecord, ApprovalRecord, RunRecord, ThreadRecord, ThreadSummary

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


async def test_the_machine_chats_leave_the_list_and_a_helpers_comes_back_while_it_asks(tmp_path: Path) -> None:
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
        # A helper run started from the review chat, in the helper's chat, asks: the helper's chat is listed while it
        # waits, the review's never (item 2761). The broker denies a review's helper's asks at once; this is a card
        # written into the store.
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
        listed: list[str] = await _ids(store, 10)
        assert set(listed) == {mine.id, helper.id} and review.id not in listed
        await store.decide_approval(ask.id, "denied", "user", "")
        left: ApprovalRecord = await store.create_left_approval(helper_run.id, "ask", "Which docs?", "question", {})
        assert set(await _ids(store, 10)) == {mine.id, helper.id}
        await store.decide_approval(left.id, "denied", "user", "")
        assert await _ids(store, 10) == [mine.id]
    finally:
        await store.close()


async def test_a_hidden_chat_and_agent_are_flagged_and_kept(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        chat, _ = await _chat(store, "Plan the garden", "ui")
        await store.set_thread_hidden(chat.id, 1_700_000_000.0)
        (row,) = await store.list_thread_summaries(10, False)
        assert row.id == chat.id and row.hidden_at == 1_700_000_000.0
        await store.set_thread_hidden(chat.id, None)
        (row,) = await store.list_thread_summaries(10, False)
        assert row.hidden_at is None
        bot: AgentRecord = await store.create_agent("Hunter", "Finds jobs", "", "", None, None, (), None, None)
        assert (await store.set_agent_hidden(bot.id, 1_700_000_000.0)).hidden_at == 1_700_000_000.0
        assert [agent.hidden_at for agent in await store.list_agents()] == [1_700_000_000.0]
        assert (await store.set_agent_hidden(bot.id, None)).model_dump() == bot.model_dump()
    finally:
        await store.close()
