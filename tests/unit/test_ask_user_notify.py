"""A question a run leaves on the chat tells the user it is there (item 797): the notification is best-effort and the
question itself is still kept when it fails."""

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

from dotagent.agent.verify import new_facts
from dotagent.runtime import Runtime
from dotagent.tools.context import ToolContext
from dotagent.tools.meta import ASK_USER_TOOL, FINISH_TOOL, build_meta_tools


def _context(runtime: Any) -> ToolContext:
    return ToolContext(
        runtime=cast(Runtime, runtime),
        browser=cast(Any, None),
        run_id="run-1",
        agent_id=None,
        thread_id="thread-1",
        mode="task",
        approvals="yolo",
        questions="leave",
        workspace=Path(),
        gate=cast(Any, SimpleNamespace(add_instruction=lambda text: None)),
        cancel=asyncio.Event(),
        output_chars=4_000,
        facts=new_facts,
    )


async def test_a_left_question_notifies_the_user() -> None:
    notifications: list[tuple[str, str]] = []
    left: list[tuple[object, ...]] = []

    async def leave(*args: object, **kwargs: object) -> SimpleNamespace:
        left.append(args)
        return SimpleNamespace(status="left")

    async def notify(title: str, message: str) -> None:
        notifications.append((title, message))

    async def left_questions(thread_id: str) -> list[object]:
        return []

    runtime = SimpleNamespace(
        approvals=SimpleNamespace(leave=leave, answering=asyncio.Lock()),
        notify=notify,
        store=SimpleNamespace(left_questions=left_questions),
    )
    tool = next(tool for tool in build_meta_tools() if tool.spec.name == ASK_USER_TOOL)
    context = _context(runtime)
    prepared = await tool.prepare({"question": "Which port should I note?"}, context)

    result = await prepared.run(context)

    assert "left for the user" in result.text
    assert left
    assert notifications == [("Dot has a question", "Which port should I note?")]


async def test_a_helpers_finish_leaves_the_owner_no_question() -> None:
    """Item 857: a helper asks the owner nothing; a finish of one that names questions is refused, and no card is left
    and no notice sent."""
    left: list[tuple[object, ...]] = []
    notifications: list[tuple[str, str]] = []

    async def leave(*args: object, **kwargs: object) -> SimpleNamespace:
        left.append(args)
        return SimpleNamespace(status="left")

    async def notify(title: str, message: str) -> None:
        notifications.append((title, message))

    async def get_run(run_id: str) -> SimpleNamespace:
        return SimpleNamespace(parent_run_id="run-parent")

    runtime = SimpleNamespace(
        approvals=SimpleNamespace(leave=leave), notify=notify, store=SimpleNamespace(get_run=get_run)
    )
    tool = next(tool for tool in build_meta_tools() if tool.spec.name == FINISH_TOOL)
    context = _context(runtime)
    prepared = await tool.prepare(
        {"answer": "Waits on a choice.", "success": False, "questions": [{"question": "Which domain?"}]}, context
    )

    result = await prepared.run(context)

    assert result.is_error and "helper asks the owner nothing" in result.text
    assert left == [] and notifications == []
