"""The result of a task the owner handled beside a chat's run reaches that chat (item 2759), served by a real server.

A lane of a chat (``[agent] chat_tasks`` above 1) that ends done while the chat's run works hands its result to that
run, which reads it at its next step as a note of Dot's, once. A chat of its own the fast model's split started (one
task a chat) that ends after the chat's run has ended waits for the chat's next run, which reads it at its first step;
no run starts for it. **Send to the chat** (``POST /api/threads/{id}/send-result``) hands a task's result on demand and
answers ``already_sent`` for one handed before. On the pages, in WebKit, the chat draws the result as Dot's line, and
a task's ⋯ menu has **Send to the chat**, whose toast says where the result went or that it had gone before.

No network and no model service is used: the scripted model plays the runs and answers for the fast model too.
"""

import asyncio
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

import httpx
import pytest
import pytest_asyncio
from playwright.async_api import Browser, BrowserContext, Page, async_playwright, expect

from dotagent.agent.attachments import UserInput
from dotagent.agent.busy import ROUTE_TOOL, SEPARATE_TOOL
from dotagent.agent.manager import RunManager
from dotagent.agent.task_results import (
    TASK_RESULT_SENT_EVENT,
    TASK_RESULT_SOURCE,
    TASK_RESULTS_KEY,
    TaskResultMark,
)
from dotagent.config import AppConfig, load_default_config
from dotagent.core.types import JsonObject
from dotagent.evals.runner import SCRIPTED_MODEL, eval_config, eval_environment, scratch_home
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.llm.types import ChatRequest, DeltaSink, ModelReply
from dotagent.runtime import Runtime, close_runtime, open_runtime
from dotagent.server import UI_SOURCE
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config
from dotagent.server.links import ui_url
from dotagent.store.models import EventRecord, RunRecord
from dotagent.tools.shell import read_login_env

pytestmark = pytest.mark.asyncio(loop_scope="module")

TOKEN: str = "task-result-test-token"
WAIT_S: float = 30.0
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_DENTIST: str = "Dr. Mehta's clinic is open on Saturday from 9 to 13."


def _finish(answer: str) -> ScriptedTurn:
    return ScriptedTurn(text="", calls=(ScriptedCall(tool="finish", arguments={"answer": answer, "success": True}),))


class _Model(ScriptedProvider):
    """Runs that finish at their first step once the gate named by a word of the owner's words is open (``gates``),
    the DENTIST task with its finding, and a fast model that says every request is one of its own."""

    def __init__(self, gates: dict[str, asyncio.Event]) -> None:
        super().__init__(_PROVIDER, [])
        self.gates: dict[str, asyncio.Event] = gates

    async def complete(self, request: ChatRequest, sink: DeltaSink) -> ModelReply:
        if any(spec.name == SEPARATE_TOOL for spec in request.tools):
            verdict: ScriptedTurn = ScriptedTurn(
                text="", calls=(ScriptedCall(tool=SEPARATE_TOOL, arguments={"separate": True}),)
            )
            return await ScriptedProvider(_PROVIDER, [verdict]).complete(request, sink)
        if any(spec.name == ROUTE_TOOL for spec in request.tools):
            routed: ScriptedTurn = ScriptedTurn(text="", calls=(ScriptedCall(tool=ROUTE_TOOL, arguments={"task": 0}),))
            return await ScriptedProvider(_PROVIDER, [routed]).complete(request, sink)
        # The owner's words are the last paragraph of a run's first message: a lane's carries the chat's words before.
        first: str = next(message.content for message in request.messages if message.role == "user")
        asked: str = first.strip().split("\n\n")[-1]
        for word, gate in self.gates.items():
            if word in asked:
                await gate.wait()
        answer: str = _DENTIST if "DENTIST" in asked else "Done."
        return await ScriptedProvider(_PROVIDER, [_finish(answer)]).complete(request, sink)


def _config(chat_tasks: int) -> AppConfig:
    config: AppConfig = eval_config(load_default_config())
    return config.model_copy(
        update={
            "agent": config.agent.model_copy(update={"busy_parallel": True, "chat_tasks": chat_tasks}),
            "models": config.models.model_copy(update={"fast": SCRIPTED_MODEL}),
        }
    )


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def login_env() -> dict[str, str]:
    return await read_login_env(load_default_config().shell.login_env_timeout_s, ())


@asynccontextmanager
async def _served(
    login_env: dict[str, str], model: _Model, chat_tasks: int
) -> AsyncIterator[tuple[Runtime, RunManager, httpx.AsyncClient, int]]:
    with scratch_home() as home, eval_environment(home, {}):
        runtime: Runtime = await open_runtime(_config(chat_tasks), login_env)
        await runtime.router.register(_PROVIDER, model)
        manager: RunManager = RunManager(runtime)
        stopping: asyncio.Event = asyncio.Event()
        listener = bind_listener("127.0.0.1", 0)
        port: int = listener.getsockname()[1]
        context: ServerContext = ServerContext(
            runtime=runtime,
            manager=manager,
            scheduler=None,
            token=TOKEN,
            host="127.0.0.1",
            port=port,
            started_at=time.time(),
            stopping=stopping,
        )
        server: DotServer = DotServer(serving_config(create_app(context)), stopping)
        serving: asyncio.Task[None] = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            while not server.started:
                assert not serving.done(), "the server stopped while starting"
                await asyncio.sleep(0.05)
            headers: dict[str, str] = {"Authorization": f"Bearer {TOKEN}"}
            async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}", headers=headers) as client:
                yield runtime, manager, client, port
        finally:
            for gate in model.gates.values():
                gate.set()
            server.should_exit = True
            stopping.set()
            await serving
            await manager.shutdown()
            await close_runtime(runtime)


async def _send(client: httpx.AsyncClient, thread_id: str, text: str) -> JsonObject:
    answer: httpx.Response = await client.post(
        f"/api/threads/{thread_id}/queue", json={"text": text, "mode": "task", "model": SCRIPTED_MODEL}
    )
    assert answer.status_code == 201, answer.text
    body: JsonObject = answer.json()
    return body


async def _send_result(client: httpx.AsyncClient, thread_id: str, status: int) -> JsonObject:
    answer: httpx.Response = await client.post(f"/api/threads/{thread_id}/send-result")
    assert answer.status_code == status, answer.text
    body: JsonObject = answer.json()
    return body


async def _start(manager: RunManager, goal: str) -> RunRecord:
    run: RunRecord = await manager.start(
        goal, "task", SCRIPTED_MODEL, None, UI_SOURCE, None, None, "standard", None, "yolo", False, ()
    )
    assert run.id in manager.active_run_ids()
    return run


async def _until(read: Callable[[], object], what: str) -> None:
    deadline: float = time.monotonic() + WAIT_S
    while True:
        got: object = read()
        if asyncio.iscoroutine(got):
            got = await got
        if got:
            return
        assert time.monotonic() < deadline, f"timed out waiting for {what}"
        await asyncio.sleep(0.05)


async def _ended(runtime: Runtime, run_id: str) -> RunRecord:
    async def done() -> bool:
        return (await runtime.store.get_run(run_id)).status in ("done", "failed", "cancelled")

    await _until(done, f"the end of {run_id}")
    return await runtime.store.get_run(run_id)


async def _results_read(runtime: Runtime, run_id: str) -> list[JsonObject]:
    """The ``steer`` events of the task results the run ``run_id`` read."""
    events: list[EventRecord] = await runtime.store.list_events(run_id, 0, 1000)
    return [event.data for event in events if event.kind == "steer" and event.data.get("source") == TASK_RESULT_SOURCE]


async def test_a_lane_that_ends_while_the_chat_works_hands_its_result_to_the_run_at_work_once(
    login_env: dict[str, str],
) -> None:
    gates: dict[str, asyncio.Event] = {"REPORT": asyncio.Event()}
    async with _served(login_env, _Model(gates), 2) as (runtime, manager, client, _port):
        main: RunRecord = await _start(manager, "Write the REPORT from the notes.")
        beside: JsonObject = await _send(client, main.thread_id, "Also find a DENTIST open on Saturday.")
        task: RunRecord = await _ended(runtime, str(beside["beside_run_id"]))
        assert task.status == "done" and (await runtime.store.get_thread(task.thread_id)).lane_of == main.thread_id

        async def told() -> bool:
            return len(await _results_read(runtime, main.id)) == 1

        await _until(told, "the main run to read the task's result")
        (read,) = await _results_read(runtime, main.id)
        assert read["of_dot"] is True and read["task_run_id"] == task.id and read["task_thread_id"] == task.thread_id
        assert isinstance(read["text"], str) and "While this chat's run worked, the owner handled" in read["text"]
        assert _DENTIST in read["text"] and isinstance(read["shown"], str) and "Dr. Mehta" in read["shown"]
        sent: EventRecord | None = await runtime.store.last_event(task.id, TASK_RESULT_SENT_EVENT)
        assert sent is not None and sent.data == {
            "chat_id": main.thread_id,
            "handed_by": "auto",
            "reached_run_id": main.id,
        }

        # Sent once: Send to the chat says so, and hands nothing again.
        again: JsonObject = await _send_result(client, task.thread_id, 200)
        assert again["status"] == "already_sent" and again["run_id"] == task.id
        assert again["chat_id"] == main.thread_id and again["reached_run_id"] == main.id
        gates["REPORT"].set()
        assert (await _ended(runtime, main.id)).status == "done"
        assert len(await _results_read(runtime, main.id)) == 1
        # The chat itself is no task of another chat.
        refused: JsonObject = await _send_result(client, main.thread_id, 422)
        assert "no task of another chat" in str(refused)


async def test_a_chat_of_its_own_that_ends_later_waits_for_the_chats_next_run_and_send_hands_a_result_once(
    login_env: dict[str, str],
) -> None:
    gates: dict[str, asyncio.Event] = {"REPORT": asyncio.Event(), "DENTIST": asyncio.Event()}
    async with _served(login_env, _Model(gates), 1) as (runtime, manager, client, _port):
        # Dot's main chat is the owner's first (item 2608), which a request never leaves: the chat below is another.
        first: RunRecord = await _start(manager, "Say hello.")
        await _ended(runtime, first.id)
        main: RunRecord = await _start(manager, "Write the REPORT from the notes.")
        beside: JsonObject = await _send(client, main.thread_id, "Also find a DENTIST open on Saturday.")
        task_run_id: str = str(beside["beside_run_id"])
        task_thread: str = (await runtime.store.get_run(task_run_id)).thread_id
        assert task_thread != main.thread_id
        gates["REPORT"].set()
        assert (await _ended(runtime, main.id)).status == "done"
        gates["DENTIST"].set()
        assert (await _ended(runtime, task_run_id)).status == "done"

        async def kept() -> bool:
            return await runtime.store.last_event(task_run_id, TASK_RESULT_SENT_EVENT) is not None

        await _until(kept, "the task's result to be kept for the chat")
        # No run started for it: it waits for the owner's next message there.
        assert [run.id for run in await runtime.store.list_runs(10, main.thread_id)] == [main.id]
        assert task_run_id in str(await runtime.store.kv_get(TASK_RESULTS_KEY))
        again: JsonObject = await _send_result(client, task_thread, 200)
        assert again["status"] == "already_sent" and again["reached_run_id"] is None

        # The chat's next run reads it at its first step, and it is no longer kept.
        queued: JsonObject = await _send(client, main.thread_id, "Now summarise the week.")
        next_id: str = str(queued["run_id"]) if isinstance(queued.get("run_id"), str) else ""
        if next_id == "":

            async def started() -> bool:
                return len(await runtime.store.list_runs(10, main.thread_id)) == 2

            await _until(started, "the chat's next run")
            next_id = (await runtime.store.list_runs(1, main.thread_id))[0].id
        await _ended(runtime, next_id)
        (read,) = await _results_read(runtime, next_id)
        assert read["task_run_id"] == task_run_id and _DENTIST in str(read["text"])
        assert task_run_id not in str(await runtime.store.kv_get(TASK_RESULTS_KEY))

        # A later run of the task, which started while nothing worked in the chat, hands nothing by itself; Send to
        # the chat hands it, once.
        await _send(client, task_thread, "Find a DENTIST open on Sunday too.")

        async def second() -> bool:
            runs: list[RunRecord] = await runtime.store.list_runs(1, task_thread)
            return runs[0].id != task_run_id and runs[0].status == "done"

        await _until(second, "the task's second run")
        later: RunRecord = (await runtime.store.list_runs(1, task_thread))[0]
        assert await runtime.store.last_event(later.id, TASK_RESULT_SENT_EVENT) is None
        sent: JsonObject = await _send_result(client, task_thread, 200)
        assert sent["status"] == "sent" and sent["run_id"] == later.id and sent["reached_run_id"] is None
        assert sent["chat_id"] == main.thread_id
        twice: JsonObject = await _send_result(client, task_thread, 200)
        assert twice["status"] == "already_sent" and twice["run_id"] == later.id


async def test_a_result_that_reaches_a_run_as_it_ends_waits_for_the_chats_next_run(login_env: dict[str, str]) -> None:
    """A result put in the inbox of a chat's run after the loop's last look at it (while its end is checked) is what the
    run's end leaves unread: it waits for the chat's next run, and the task's run says no run read it, so it is not
    lost behind an "already sent"."""
    gates: dict[str, asyncio.Event] = {"REPORT": asyncio.Event()}
    async with _served(login_env, _Model(gates), 2) as (runtime, manager, client, _port):
        main: RunRecord = await _start(manager, "Write the REPORT from the notes.")
        beside: JsonObject = await _send(client, main.thread_id, "Also find a DENTIST open on Saturday.")
        task: RunRecord = await _ended(runtime, str(beside["beside_run_id"]))
        gates["REPORT"].set()
        ended: RunRecord = await _ended(runtime, main.id)
        mark: TaskResultMark = TaskResultMark(
            task_run_id=task.id,
            task_thread_id=task.thread_id,
            shown="“Find a dentist” with Dot: Dr. Mehta",
            handed_by="auto",
        )
        late: UserInput = UserInput(
            text="[system note] the result", files=(), question_id=None, vouches=False, said="", reaction="note",
            of_dot=True, task_result=mark,
        )  # fmt: skip
        # The end's own step, driven at the race it closes.
        await manager._keep_answers(ended, "done", [late])
        assert task.id in str(await runtime.store.kv_get(TASK_RESULTS_KEY))
        sent: EventRecord | None = await runtime.store.last_event(task.id, TASK_RESULT_SENT_EVENT)
        assert sent is not None and sent.data["reached_run_id"] is None
        queued: JsonObject = await _send(client, main.thread_id, "Now summarise the week.")
        assert queued is not None

        async def read_next() -> bool:
            runs: list[RunRecord] = await runtime.store.list_runs(1, main.thread_id)
            return runs[0].id != main.id and any(
                one["task_run_id"] == task.id for one in await _results_read(runtime, runs[0].id)
            )

        await _until(read_next, "the chat's next run to read the kept result")
        assert task.id not in str(await runtime.store.kv_get(TASK_RESULTS_KEY))


async def _page(browser: Browser, port: int, run_id: str, width: int) -> Page:
    phone: bool = width < 600
    context: BrowserContext = await browser.new_context(
        viewport={"width": width, "height": 844 if phone else 900},
        reduced_motion="reduce",
        has_touch=phone,
        is_mobile=phone,
    )
    page: Page = await context.new_page()
    await page.goto(ui_url("127.0.0.1", port, TOKEN))
    await page.goto(f"http://127.0.0.1:{port}/#/runs/{run_id}")
    await expect(page.locator(".dock .composer").last).to_be_visible()
    return page


async def _send_from_menu(page: Page) -> None:
    """Press the chat's ⋯ and its **Send to the chat**. The menu reads its choices as it opens, and the page learns
    that it is a task once it has read the chat's tasks: it is opened again until the choice is there."""
    more = page.get_by_test_id("chat-more").last
    await expect(more).to_be_visible()
    choice = page.get_by_role("menuitem", name="Send to the chat")
    deadline: float = time.monotonic() + WAIT_S
    while True:
        await more.click()
        await expect(page.get_by_role("menu")).to_be_visible()
        if await choice.count() == 1:
            await choice.click()
            return
        assert time.monotonic() < deadline, "the task's menu never offered Send to the chat"
        await page.keyboard.press("Escape")
        await asyncio.sleep(0.2)


@pytest.mark.browser
async def test_the_pages_draw_a_tasks_result_in_the_chat_and_send_it_from_the_tasks_menu_once(
    login_env: dict[str, str],
) -> None:
    gates: dict[str, asyncio.Event] = {"REPORT": asyncio.Event()}
    async with (
        _served(login_env, _Model(gates), 2) as (runtime, manager, client, port),
        async_playwright() as playwright,
    ):
        main: RunRecord = await _start(manager, "Write the REPORT from the notes.")
        beside: JsonObject = await _send(client, main.thread_id, "Also find a DENTIST open on Saturday.")
        task: RunRecord = await _ended(runtime, str(beside["beside_run_id"]))

        async def told() -> bool:
            return len(await _results_read(runtime, main.id)) == 1

        await _until(told, "the main run to read the task's result")
        browser: Browser = await playwright.webkit.launch(headless=True)
        try:
            # The chat draws the result as Dot's line, never as the owner's message.
            desk: Page = await _page(browser, port, main.id, 1280)
            # It stands in the run's work, as a helper's report and a chat's note do.
            line = desk.locator("[data-task-result]")
            await expect(line).to_have_count(1)
            await expect(line).to_contain_text("A task's result reached this chat:")
            await expect(line).to_contain_text("Dr. Mehta")
            await expect(desk.locator(".user-message", has_text="the owner handled")).to_have_count(0)
            # The task's ⋯ menu: its end sent the result, so Send to the chat says it went before.
            lane: Page = await _page(browser, port, task.id, 1280)
            await _send_from_menu(lane)
            await expect(lane.locator(".toast", has_text="This result was already sent to")).to_be_visible()
            gates["REPORT"].set()
            await _ended(runtime, main.id)
            # An earlier turn draws it as the same line once the owner wrote again, never as their message.
            await _send(client, main.thread_id, "Thanks, now summarise.")

            async def next_ended() -> bool:
                runs: list[RunRecord] = await runtime.store.list_runs(1, main.thread_id)
                return runs[0].id != main.id and runs[0].status == "done"

            await _until(next_ended, "the chat's next run")
            await desk.reload()
            await expect(desk.locator("[data-task-result]")).to_have_count(1)
            await expect(desk.locator(".user-message", has_text="the owner handled")).to_have_count(0)
            # A later run of the task, with nothing at work in the chat, sends nothing until the owner asks, once.
            await _send(client, task.thread_id, "Find a DENTIST open on Sunday too.")

            async def second() -> bool:
                runs: list[RunRecord] = await runtime.store.list_runs(1, task.thread_id)
                return runs[0].id != task.id and runs[0].status == "done"

            await _until(second, "the task's second run")
            later: RunRecord = (await runtime.store.list_runs(1, task.thread_id))[0]
            phone: Page = await _page(browser, port, later.id, 390)
            await _send_from_menu(phone)
            await expect(phone.locator(".toast", has_text="The result went to")).to_be_visible()
            assert await runtime.store.last_event(later.id, TASK_RESULT_SENT_EVENT) is not None
            wide: bool = await phone.evaluate(
                "() => document.documentElement.scrollWidth > document.documentElement.clientWidth"
            )
            assert not wide
            await _send_from_menu(phone)
            await expect(phone.locator(".toast", has_text="This result was already sent to")).to_be_visible()
        finally:
            await browser.close()
