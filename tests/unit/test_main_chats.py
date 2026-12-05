"""Each bot's main chat (item 2608): the owner's first new chat with a bot becomes its main chat and stays it while
newer chats come; Start fresh moves the pointer only, so the chat it leaves keeps everything and is still listed; the
next new chat becomes the main chat; a lane, a team's chat and a schedule's never do; the one projection every list
reads says which chat is whose main chat."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from dotagent.store.db import MAIN_CHAT_KEY, Store
from dotagent.store.models import DOT_AGENT_ID, AgentRecord, RunRecord, ThreadRecord, ThreadSummary

pytestmark = pytest.mark.asyncio

_MODEL: str = "ollama:none"
_OWNERS: tuple[str, ...] = ("ui", "cli")


async def _run(store: Store, thread: ThreadRecord, source: str, agent_id: str | None) -> RunRecord:
    run: RunRecord = await store.create_run(
        thread.id, thread.title, "task", _MODEL, None, source, "medium", "standard", None, "ask", False, agent_id, None
    )
    await store.finish_run(run.id, "done", "Done.")
    return run


async def _chat(store: Store, title: str, source: str, agent_id: str | None) -> ThreadRecord:
    thread: ThreadRecord = await store.create_thread(title, source)
    await _run(store, thread, source, agent_id)
    return thread


async def _listed(store: Store) -> dict[str, str | None]:
    rows: list[ThreadSummary] = await store.list_thread_summaries(50, False)
    return {row.id: row.main_of for row in rows}


async def _dots(store: Store) -> str | None:
    home: ThreadSummary | None = await store.dot_home_chat(_OWNERS, False)
    return None if home is None else home.id


async def test_the_first_new_chat_is_the_main_chat_until_start_fresh_and_the_next_new_chat_follows(
    tmp_path: Path,
) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        first: ThreadRecord = await _chat(store, "Plan the garden", "ui", None)
        assert await store.main_chat_pointers() == {DOT_AGENT_ID: first.id}
        # A newer chat, and a follow-up in it, leave the main chat where it is.
        newer: ThreadRecord = await _chat(store, "Book a dentist", "ui", None)
        await _run(store, newer, "ui", None)
        assert await _dots(store) == first.id
        assert await _listed(store) == {first.id: DOT_AGENT_ID, newer.id: None}
        assert await store.is_main_chat(first.id) and not await store.is_main_chat(newer.id)
        # Start fresh: no main chat; the chat it left is listed as before, with its runs, and its revision moved.
        before: int = await store.thread_revision(first.id)
        await store.start_fresh(DOT_AGENT_ID, first.id)
        assert await _dots(store) is None
        assert await _listed(store) == {first.id: None, newer.id: None}
        assert len(await store.list_runs(10, first.id)) == 1
        assert await store.thread_revision(first.id) > before
        # A follow-up in an old chat does not make it the main chat again; the next new chat does.
        await _run(store, first, "ui", None)
        assert await _dots(store) is None
        fresh: ThreadRecord = await _chat(store, "Write the report", "cli", None)
        assert await _dots(store) == fresh.id
        assert (await _listed(store))[fresh.id] == DOT_AGENT_ID
    finally:
        await store.close()


async def test_a_main_chat_deleted_leaves_the_bot_none_and_its_next_new_chat_is_the_main_one(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        first: ThreadRecord = await _chat(store, "Plan the garden", "ui", None)
        older: ThreadRecord = await _chat(store, "Book a dentist", "ui", None)
        await store.delete_threads([first.id])
        # The older chat is not taken for it: the bot starts fresh, as the owner's delete leaves it.
        assert await _dots(store) is None
        await _run(store, older, "ui", None)
        assert await _dots(store) is None
        fresh: ThreadRecord = await _chat(store, "Write the report", "ui", None)
        assert await _dots(store) == fresh.id
    finally:
        await store.close()


async def test_each_agent_has_its_own_and_lanes_teams_and_schedules_are_no_main_chat(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        bot: AgentRecord = await store.create_agent("Hunter", "Finds jobs", "", "", None, None, (), None, None)
        scheduled: ThreadRecord = await _chat(store, "Morning brief", "schedule", None)
        team = await store.create_team("Writers", "Write the reports", [], None)
        with_team: ThreadRecord = await store.create_thread("Team report", "ui", team.id)
        await _run(store, with_team, "ui", None)
        assert await store.main_chat_pointers() == {}
        dots: ThreadRecord = await _chat(store, "Plan the garden", "ui", None)
        lane: ThreadRecord | None = await store.create_lane(dots.id, "A side task", 3)
        assert lane is not None
        await _run(store, lane, "ui", None)
        hunters: ThreadRecord = await _chat(store, "Find a job", "ui", bot.id)
        assert await store.main_chat_pointers() == {DOT_AGENT_ID: dots.id, bot.id: hunters.id}
        homes: dict[str, ThreadSummary] = await store.agent_home_chats(_OWNERS, False, None)
        assert {agent: home.id for agent, home in homes.items()} == {bot.id: hunters.id}
        listed: dict[str, str | None] = await _listed(store)
        assert listed[hunters.id] == bot.id and listed[dots.id] == DOT_AGENT_ID and listed[scheduled.id] is None
        # Start fresh with the agent leaves Dot's main chat as it was; deleting the agent forgets its pointer.
        await store.start_fresh(bot.id, hunters.id)
        assert await store.agent_home_chats(_OWNERS, False, bot.id) == {}
        assert await _dots(store) == dots.id
        await store.delete_agent(bot.id)
        assert await store.main_chat_pointers() == {DOT_AGENT_ID: dots.id}
    finally:
        await store.close()


async def test_deleting_an_agent_moves_its_main_chats_revision_without_deleting_it(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        bot: AgentRecord = await store.create_agent("Hunter", "Finds jobs", "", "", None, None, (), None, None)
        # An older agent chat can be owned by its latest run even when the thread has no agent binding.
        main: ThreadRecord = await _chat(store, "Find a job", "ui", bot.id)
        assert (await store.get_thread(main.id)).agent_id is None
        assert await store.is_main_chat(main.id)
        assert (await _listed(store))[main.id] == bot.id
        before: int = await store.newest_thread_revision()

        await store.delete_agent(bot.id)

        assert await store.main_chat_pointers() == {}
        assert (await _listed(store))[main.id] is None
        assert not await store.is_main_chat(main.id)
        assert len(await store.list_runs(10, main.id)) == 1
        assert [(row.thread_id, row.deleted) for row in await store.thread_revisions_after(before)] == [
            (main.id, False)
        ]
    finally:
        await store.close()


async def test_a_store_from_before_keeps_each_bots_home_chat_as_its_main_chat(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        bot: AgentRecord = await store.create_agent("Hunter", "Finds jobs", "", "", None, None, (), None, None)
        await _chat(store, "Plan the garden", "ui", None)
        dots: ThreadRecord = await _chat(store, "Book a dentist", "ui", None)
        hunters: ThreadRecord = await _chat(store, "Find a job", "ui", bot.id)
    finally:
        await store.close()
    # A store from before item 2608 holds no pointer.
    with closing(sqlite3.connect(tmp_path / "dot.db")) as connection:
        connection.execute("DELETE FROM kv WHERE key LIKE ?", (f"{MAIN_CHAT_KEY}%",))
        connection.commit()
    store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        # Each bot has its home chat, the one of the latest activity, until the daemon's start stores it.
        assert await _dots(store) == dots.id
        assert await store.seed_main_chats(_OWNERS, False) == {DOT_AGENT_ID: dots.id, bot.id: hunters.id}
        # Stored now: a newer chat with Dot does not take its place, and a second seeding stores nothing.
        await _chat(store, "Write the report", "ui", None)
        assert await _dots(store) == dots.id
        assert await store.seed_main_chats(_OWNERS, False) == {}
    finally:
        await store.close()


async def test_a_main_chat_that_became_an_agents_is_no_longer_dots(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        bot: AgentRecord = await store.create_agent("Scribe", "Writes notes", "", "", None, None, (), None, None)
        main: ThreadRecord = await _chat(store, "Weekly note", "ui", None)
        other: ThreadRecord = await _chat(store, "Plan the garden", "ui", None)
        assert await _dots(store) == main.id
        # A message to Scribe in Dot's main chat binds it to Scribe: it is Scribe's chat now, not Dot's.
        await store.bind_thread_agent(main.id, bot.id)
        await _run(store, main, "ui", bot.id)
        assert (await _listed(store))[main.id] is None
        assert (await store.main_chat_pointers())[DOT_AGENT_ID] == main.id
        assert not await store.is_main_chat(main.id)
        assert await _dots(store) == other.id, "Dot's home chat, as before a pointer"
        # Dot's next new chat takes the pointer's place.
        fresh: ThreadRecord = await _chat(store, "Write the report", "ui", None)
        assert await _dots(store) == fresh.id
        assert (await _listed(store))[fresh.id] == DOT_AGENT_ID
    finally:
        await store.close()
