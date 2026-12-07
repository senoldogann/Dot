"""A chat opens at its newest message, whatever message it was left on (the owner's report of 2026-12-07, item 2748).
A long chat is scrolled so an older message is at the top, another chat is opened, a new message arrives in the first,
and coming back shows the newest message in sight over the composer, the conversation drawn, and no arrow down. The
other chat opened meanwhile stands at its end too. Wide and at a phone's width, in Chrome, with reduced motion."""

import asyncio
import re
import time
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from playwright.async_api import Page, async_playwright

from dotagent.agent.manager import RunManager
from dotagent.config import load_config
from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config
from dotagent.server.links import ui_url
from dotagent.store.models import RunRecord
from dotagent.tools.meta import FINISH_TOOL

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

TOKEN = "chat-opens-at-newest-token"
_PROVIDER = parse_model_ref(SCRIPTED_MODEL).provider
_LONG = "\n\n".join(f"Paragraph {index} of a long note the reader can scroll through." for index in range(14))
_GOALS = tuple(f"HARBOUR {index}: write the long page." for index in range(4))
_OTHER = "SHORE: write one short line."
_EXTRA = "HARBOUR again: one more page arrived while the reader was away."
_RUN_WAIT_S = 30.0
# How far the newest message's foot may stand below the visible part of the conversation.
_FOOT_SLACK_PX = 2


def _finish(answer: str) -> ScriptedTurn:
    return ScriptedTurn(text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": answer, "success": True}),))


def _script() -> list[ScriptedTurn]:
    return [*(_finish(_LONG) for _ in _GOALS), _finish("The shore is quiet."), _finish(_LONG)]


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[Runtime]:
    home = tmp_path_factory.mktemp("home")
    (home / "config.toml").write_text(
        "[browser]\nheadless = true\n\n[agent]\nplaybooks = false"
        f'\ngoal_mode = false\n\n[models]\nmain = "{SCRIPTED_MODEL}"\n'
        f'review = "{SCRIPTED_MODEL}"\n\n[memory]\nembed_enabled = false',
        encoding="utf-8",
    )
    patch = pytest.MonkeyPatch()
    patch.setenv("DOT_HOME", str(home))
    patch.setenv("DOT_CHROME_DIR", str(tmp_path_factory.mktemp("chrome")))
    built = await build_runtime(load_config(home / "config.toml"))
    await built.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, _script()))
    try:
        yield built
    finally:
        await close_runtime(built)
        patch.undo()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def served(runtime: Runtime) -> AsyncIterator[tuple[RunManager, str]]:
    manager = RunManager(runtime)
    try:
        stopping = asyncio.Event()
        listener = bind_listener("127.0.0.1", 0)
        port = listener.getsockname()[1]
        context = ServerContext(
            runtime=runtime,
            manager=manager,
            scheduler=None,
            token=TOKEN,
            host="127.0.0.1",
            port=port,
            started_at=time.time(),
            stopping=stopping,
        )
        server = DotServer(serving_config(create_app(context)), stopping)
        serving = asyncio.create_task(server.serve(sockets=[listener]))
        while not server.started:
            assert not serving.done(), "the server stopped while starting"
            await asyncio.sleep(0.05)
        try:
            yield manager, f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            stopping.set()
            await serving
    finally:
        await manager.shutdown()


async def _start(manager: RunManager, goal: str, thread_id: str | None) -> RunRecord:
    return await manager.start(
        goal, "task", SCRIPTED_MODEL, thread_id, "test", None, None, "standard", None, "yolo", False, ()
    )


_PUT_AT_TOP = """() => {
  const nodes = [...document.querySelectorAll('[data-message^="u:"]')];
  const node = nodes[1];
  if (!node) return null;
  const thread = document.querySelector('.run-thread');
  const box = thread && thread.scrollHeight > thread.clientHeight + 4 ? thread : document.scrollingElement;
  const viewTop = box === document.scrollingElement ? 0 : box.getBoundingClientRect().top;
  box.scrollTop += node.getBoundingClientRect().top - viewTop;
  return node.dataset.message;
}"""

# Where the newest message stands against the part of the conversation in sight (above the composer), and how many
# messages show in that part: none is the black transcript the owner saw.
_NEWEST = """() => {
  const thread = document.querySelector('.run-thread');
  const box = thread && thread.scrollHeight > thread.clientHeight + 4 ? thread : document.scrollingElement;
  const top = box === document.scrollingElement ? 0 : box.getBoundingClientRect().top;
  const composer = document.querySelector('.run-main .dock');
  const boxBottom = box === document.scrollingElement ? window.innerHeight : box.getBoundingClientRect().bottom;
  const bottom = composer ? Math.min(boxBottom, composer.getBoundingClientRect().top) : boxBottom;
  const nodes = [...document.querySelectorAll('[data-message]')]
    .filter((node) => node.getBoundingClientRect().height > 0);
  const last = nodes[nodes.length - 1];
  if (!last) return null;
  const rect = last.getBoundingClientRect();
  const shown = nodes.filter((node) => {
    const edges = node.getBoundingClientRect();
    return edges.bottom > top && edges.top < bottom;
  }).length;
  return { id: last.dataset.message, foot: Math.round(rect.bottom - bottom), head: Math.round(rect.top - top), shown };
}"""


async def _open_from_the_side(page: Page, title: str, goal: str, phone: bool) -> None:
    if phone:
        await page.get_by_role("button", name="Show sidebar").click()
    await page.locator("a.side-run", has_text=title).first.click()
    await page.wait_for_function(
        "goal => document.querySelector('.run-main h1')?.textContent === goal", arg=goal, timeout=15000
    )


async def _finished(manager: RunManager, goal: str, thread_id: str | None) -> RunRecord:
    run = await _start(manager, goal, thread_id)
    async with asyncio.timeout(_RUN_WAIT_S):
        assert (await manager.wait(run.id)).status == "done"
    return run


async def _assert_at_the_newest(page: Page, where: str) -> None:
    """The newest message's foot stands in sight, messages are drawn there, and the arrow down is not offered."""
    newest = await page.evaluate(_NEWEST)
    assert newest is not None, (where, "the chat has messages")
    assert newest["foot"] <= _FOOT_SLACK_PX, (where, "the newest message's foot is in sight", newest)
    assert newest["shown"] >= 1, (where, "the conversation is drawn, not blank", newest)
    jump = page.get_by_role("button", name=re.compile(r"^Jump to (latest|the answer)$"))
    assert await jump.count() == 0 or not await jump.first.is_visible(), (where, "no arrow down at the newest message")


async def test_a_chat_opens_at_its_newest_message_whatever_message_it_was_left_on(
    served: tuple[RunManager, str],
) -> None:
    manager, address = served
    first = await _finished(manager, _GOALS[0], None)
    for goal in _GOALS[1:]:
        await _finished(manager, goal, first.thread_id)
    await _finished(manager, _OTHER, None)
    # A newer message than the one the reader stops on.
    extra = await _finished(manager, _EXTRA, first.thread_id)
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        try:
            for width in (1280, 390):
                phone = width < 500
                context = await browser.new_context(
                    viewport={"width": width, "height": 800},
                    is_mobile=phone,
                    has_touch=phone,
                    reduced_motion="reduce",
                )
                page = await context.new_page()
                errors: list[str] = []
                page.on("pageerror", lambda error, found=errors: found.append(str(error)))
                await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
                await page.goto(ui_url("127.0.0.1", int(address.rpartition(":")[2]), TOKEN))
                await page.goto(f"{address}/#/runs/{extra.id}")
                await page.wait_for_selector(".run-main", timeout=15000)
                await page.wait_for_function(
                    "() => document.querySelectorAll('[data-message^=\"u:\"]').length >= 2", timeout=15000
                )
                await page.wait_for_timeout(300)
                await _assert_at_the_newest(page, f"{width}: the chat opened")
                message_id = await page.evaluate(_PUT_AT_TOP)
                assert message_id, "the older message is in the chat"
                await page.wait_for_timeout(50)
                assert await page.evaluate(_PUT_AT_TOP) == message_id
                await _open_from_the_side(page, "SHORE", _OTHER, phone)
                await page.wait_for_timeout(300)
                await _assert_at_the_newest(page, f"{width}: the other chat")
                await _open_from_the_side(page, "HARBOUR", _EXTRA, phone)
                await page.wait_for_timeout(300)
                await _assert_at_the_newest(page, f"{width}: back in the chat left on an older message")
                assert errors == [], errors
                await context.close()
        finally:
            await browser.close()
