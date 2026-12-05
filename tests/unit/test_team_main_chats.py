"""Each team's main chat (item 2650), as each bot's (item 2608, test_main_chats.py): the owner's first new chat with a
team becomes its main chat and stays it while newer chats come; Start fresh moves the pointer only, so the chat it
leaves keeps everything and is still listed; the next new chat becomes the main chat; a schedule's chat and a lane never
do; a main chat deleted leaves none; removing the team forgets its pointer; a store from before keeps the team's latest
chat with the owner as its main chat."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from dotagent.store.db import MAIN_CHAT_KEY, TEAM_MAIN_CHAT_KEY, Store
from dotagent.store.models import DOT_AGENT_ID, RunRecord, TeamRecord, ThreadRecord, ThreadSummary

pytestmark = pytest.mark.asyncio

_MODEL: str = "ollama:none"
_OWNERS: tuple[str, ...] = ("ui", "cli")


async def _run(store: Store, thread: ThreadRecord, source: str) -> RunRecord:
    run: RunRecord = await store.create_run(
        thread.id, thread.title, "task", _MODEL, None, source, "medium", "standard", None, "ask", False, None, None
    )
    await store.finish_run(run.id, "done", "Done.")
    return run


async def _team_chat(store: Store, team: TeamRecord, title: str, source: str) -> ThreadRecord:
    thread: ThreadRecord = await store.create_thread(title, source, team.id)
    await _run(store, thread, source)
    return thread


async def _main(store: Store, team: TeamRecord) -> str | None:
    home: ThreadSummary | None = (await store.team_main_chats(_OWNERS, False)).get(team.id)
    return None if home is None else home.id


async def test_a_teams_first_new_chat_is_its_main_chat_until_start_fresh_and_the_next_new_chat_follows(
    tmp_path: Path,
) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        team: TeamRecord = await store.create_team("Writers", "Write the reports", [], None)
        first: ThreadRecord = await _team_chat(store, team, "Plan the launch", "ui")
        assert await store.team_main_chat_pointers() == {team.id: first.id}
        # A team's chat is no bot's: Dot's pointer is not touched.
        assert await store.main_chat_pointers() == {}
        # A newer chat, and a follow-up in it, leave the main chat where it is.
        newer: ThreadRecord = await _team_chat(store, team, "Weekly report", "ui")
        await _run(store, newer, "ui")
        assert await _main(store, team) == first.id
        assert await store.is_main_chat(first.id) and not await store.is_main_chat(newer.id)
        # Start fresh: no main chat; the chat it left stays listed with its run, and its revision moved.
        before: int = await store.thread_revision(first.id)
        await store.start_fresh_team(team.id, first.id)
        assert await _main(store, team) is None
        assert not await store.is_main_chat(first.id)
        listed: list[ThreadSummary] = await store.list_thread_summaries(50, False, team.id)
        assert {chat.id for chat in listed} == {first.id, newer.id}
        assert len(await store.list_runs(10, first.id)) == 1
        assert await store.thread_revision(first.id) > before
        # A follow-up in an old chat does not make it the main chat again; the next new chat does, from `dotx` too.
        await _run(store, first, "ui")
        assert await _main(store, team) is None
        fresh: ThreadRecord = await _team_chat(store, team, "Write the report", "cli")
        assert await _main(store, team) == fresh.id
    finally:
        await store.close()


async def test_a_schedules_chat_and_a_lane_are_no_teams_main_chat_and_each_team_has_its_own(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        writers: TeamRecord = await store.create_team("Writers", "Write the reports", [], None)
        sellers: TeamRecord = await store.create_team("Sellers", "Find clients", [], None)
        await _team_chat(store, writers, "Morning brief", "schedule")
        assert await store.team_main_chat_pointers() == {}
        main: ThreadRecord = await _team_chat(store, writers, "Plan the launch", "ui")
        lane: ThreadRecord | None = await store.create_lane(main.id, "A side task", 3)
        assert lane is not None
        await _run(store, lane, "ui")
        theirs: ThreadRecord = await _team_chat(store, sellers, "Find leads", "ui")
        assert await store.team_main_chat_pointers() == {writers.id: main.id, sellers.id: theirs.id}
        await store.start_fresh_team(sellers.id, theirs.id)
        assert await _main(store, writers) == main.id
        assert await _main(store, sellers) is None
    finally:
        await store.close()


async def test_a_teams_main_chat_deleted_leaves_none_and_removing_the_team_forgets_its_pointer(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        team: TeamRecord = await store.create_team("Writers", "Write the reports", [], None)
        first: ThreadRecord = await _team_chat(store, team, "Plan the launch", "ui")
        older: ThreadRecord = await _team_chat(store, team, "Weekly report", "ui")
        await store.delete_threads([first.id])
        # The pointer names a chat that is gone: the team has none, not the other chat.
        assert await _main(store, team) is None
        next_one: ThreadRecord = await _team_chat(store, team, "Write the report", "ui")
        assert await _main(store, team) == next_one.id
        assert older.id != next_one.id
        await store.delete_team(team.id)
        assert await store.team_main_chat_pointers() == {}
        # Its chats stay, as Dot's, and none becomes Dot's main chat by it.
        assert not await store.is_main_chat(next_one.id)
    finally:
        await store.close()


async def test_a_store_from_before_keeps_each_teams_latest_chat_as_its_main_chat(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        team: TeamRecord = await store.create_team("Writers", "Write the reports", [], None)
        await _team_chat(store, team, "Plan the launch", "ui")
        latest: ThreadRecord = await _team_chat(store, team, "Weekly report", "ui")
        await _team_chat(store, team, "Morning brief", "schedule")
    finally:
        await store.close()
    # A store from before item 2650 holds no team's pointer.
    with closing(sqlite3.connect(tmp_path / "dot.db")) as connection:
        connection.execute("DELETE FROM kv WHERE key LIKE ?", (f"{TEAM_MAIN_CHAT_KEY}%",))
        connection.commit()
    store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        # The team has its latest chat with the owner (not the schedule's), until the daemon's start stores it.
        assert await _main(store, team) == latest.id
        assert await store.seed_team_main_chats(_OWNERS, False) == {team.id: latest.id}
        # Stored now: a newer chat with the team does not take its place, and a second seeding stores nothing.
        await _team_chat(store, team, "Write the report", "ui")
        assert await _main(store, team) == latest.id
        assert await store.seed_team_main_chats(_OWNERS, False) == {}
        # The bots' pointers are not the teams'.
        assert all(not key.startswith(MAIN_CHAT_KEY) for key in await store.team_main_chat_pointers())
        assert DOT_AGENT_ID not in await store.team_main_chat_pointers()
    finally:
        await store.close()
