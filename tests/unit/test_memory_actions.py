"""The notes are two tools (item 2775): ``memory_search`` reads them, and ``memory`` writes them with three actions, the
saving, correcting and forgetting of notes, which were ``memory_save``, ``memory_update`` and ``memory_forget``. A
call is held to the limits of its action, judged by the name of the action it was, and refused with the words that
tell what it can send when it is wrong; an agent allowed only to read the notes is not allowed to write them."""

from types import SimpleNamespace
from typing import Any, cast

import pytest

from dotagent.agent.executor import call_traits
from dotagent.core.errors import ToolInputError
from dotagent.tools.base import RegisteredTool
from dotagent.tools.context import ToolContext
from dotagent.tools.memory import MEMORY_ACTIONS, MEMORY_TOOL, build_memory_tools
from dotagent.tools.registry import RENAMED_TOOLS, current_tool_names

_TOOLS: dict[str, RegisteredTool] = {tool.spec.name: tool for tool in build_memory_tools(600)}
_TOOL: RegisteredTool = _TOOLS[MEMORY_TOOL]
_SEARCH: RegisteredTool = _TOOLS["memory_search"]


def _context(mode: str) -> ToolContext:
    return cast(ToolContext, SimpleNamespace(mode=mode))


def test_the_notes_are_a_read_tool_and_a_write_tool() -> None:
    assert [tool.spec.name for tool in build_memory_tools(600)] == ["memory_search", "memory"]


def test_the_schema_lists_the_write_actions_and_every_field_of_every_action() -> None:
    properties: dict[str, Any] = cast(dict[str, Any], _TOOL.spec.parameters["properties"])
    assert set(properties) == {"action", "content", "tags", "valid_days", "subject", "kind", "memory_id"}
    assert properties["action"]["enum"] == list(MEMORY_ACTIONS) == ["save", "update", "forget"]
    assert _TOOL.spec.parameters["required"] == ["action"]


def test_the_description_names_the_limit_of_a_note_once() -> None:
    assert _TOOL.spec.description.count("at most 600 characters") == 1


@pytest.mark.parametrize("action", ["save", "update", "forget"])
def test_a_write_is_held_to_the_limits_of_its_action(action: str) -> None:
    traits = call_traits(_TOOL, {"action": action})
    assert (traits.parallel_safe, traits.timeout_s, traits.retry) == (False, 60.0, False)


def test_a_search_runs_beside_other_calls() -> None:
    assert _SEARCH.parallel_safe


@pytest.mark.asyncio
async def test_an_action_there_is_not_is_refused_with_the_actions_there_are() -> None:
    for asked in ({"action": "delete"}, {"action": "search", "query": "tea"}, {}):
        with pytest.raises(ToolInputError, match="action must be one of save, update, forget") as refused:
            await _TOOL.prepare(asked, _context("chat"))
        assert "Nothing was run" in refused.value.message


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("arguments", "said"),
    [
        ({"action": "save", "content": "The owner likes tea.", "memory_id": "mem_abcd1234"}, "memory_id"),
        ({"action": "forget", "memory_id": "mem_abcd1234", "content": "The owner likes tea."}, "content"),
        ({"action": "update", "memory_id": "mem_abcd1234", "content": "The owner likes tea."}, "tags"),
        ({"action": "save"}, "content"),
    ],
)
async def test_a_field_of_another_action_or_a_field_missing_is_refused_before_anything_runs(
    arguments: Any, said: str
) -> None:
    with pytest.raises(ToolInputError, match=said):
        await _TOOL.prepare(arguments, _context("chat"))


@pytest.mark.asyncio
async def test_an_action_is_judged_by_the_name_the_tool_had_so_that_rules_and_the_audit_read_as_before() -> None:
    saved = await _TOOL.prepare({"action": "save", "content": "The owner likes tea."}, _context("chat"))
    found = await _SEARCH.prepare({"query": "tea"}, _context("chat"))
    assert (saved.action.tool, saved.action.kind) == ("memory_save", "memory_write")
    assert (found.action.tool, found.action.kind) == ("memory_search", "memory_read")


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "arguments",
    [
        {"action": "update", "memory_id": "mem_abcd1234", "content": "A new note.", "tags": []},
        {"action": "forget", "memory_id": "mem_abcd1234"},
    ],
)
async def test_a_research_run_keeps_notes_but_changes_none(arguments: Any) -> None:
    with pytest.raises(ToolInputError, match="not available in research mode"):
        await _TOOL.prepare(arguments, _context("research"))
    assert _TOOL.modes == {"task", "chat", "research"}


@pytest.mark.asyncio
async def test_a_research_run_may_save_and_search() -> None:
    save = await _TOOL.prepare({"action": "save", "content": "The owner likes tea."}, _context("research"))
    search = await _SEARCH.prepare({"query": "tea"}, _context("research"))
    assert (save.action.kind, search.action.kind) == ("memory_write", "memory_read")


def test_a_list_of_tools_saved_before_names_the_tool_that_has_the_work_now() -> None:
    assert {name: RENAMED_TOOLS[name] for name in ("memory_save", "memory_update", "memory_forget")} == {
        "memory_save": "memory",
        "memory_update": "memory",
        "memory_forget": "memory",
    }
    assert current_tool_names(["read_file", "memory_forget", "memory_save", "memory"]) == ("read_file", "memory")


def test_an_agent_allowed_only_to_search_the_notes_is_not_allowed_to_write_them() -> None:
    assert "memory_search" not in RENAMED_TOOLS
    assert current_tool_names(["read_file", "memory_search"]) == ("read_file", "memory_search")
