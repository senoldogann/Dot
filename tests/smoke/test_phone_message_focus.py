"""A held message and the times a drag shows, on a phone (items 2449 and 2450). Holding Dot's answer dims and blurs the
conversation, keeps the answer sharp where it was, floats its reactions over it and puts its menu under it; "What each
reaction does" lists them with their words, and a pick stands under the answer. Holding your message shows no
reactions, its menu at its own side. Dragging the conversation to the left slides its rows and shows each message's
time in a column at the right; letting go puts them back, and a scroll or a drag to the right shows none. A Mac's window
shows the time where the pointer rests. A real server on a scripted model, in WebKit."""

import asyncio
import re
import time
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from message_hold import HOLD, HOLD_MS
from playwright.async_api import Browser, BrowserContext, Locator, Page, async_playwright, expect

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

TOKEN: str = "message-focus-token"
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
ASKED: str = "Which way does the river run?"
ANSWER: str = "Down to the sea, past the old mill."
# A finger that touches `selector` and moves by each of `steps` (x, y) in turn, with a frame between, then lifts unless
# told to stay: pointer events of the touch kind, which Playwright's touch screen has no way to drag.
DRAG: str = """async ([selector, steps, lift]) => {
  const target = document.querySelector(selector);
  const box = target.getBoundingClientRect();
  const start = { x: box.left + box.width / 2, y: box.top + Math.min(12, box.height / 2) };
  const at = (x, y) => ({ clientX: x, clientY: y, bubbles: true, pointerType: "touch", pointerId: 9, isPrimary: true });
  target.dispatchEvent(new PointerEvent("pointerdown", at(start.x, start.y)));
  let x = start.x;
  let y = start.y;
  for (const [dx, dy] of steps) {
    x += dx;
    y += dy;
    target.dispatchEvent(new PointerEvent("pointermove", at(x, y)));
    await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
  }
  if (lift) {
    target.dispatchEvent(new PointerEvent("pointerup", at(x, y)));
  }
}"""
LEFT: list[list[int]] = [[-6, 0], [-12, 1], [-20, 1], [-30, 2], [-30, 2]]
# How far the rows of the conversation stand from where they belong: the translate a drag set on them, in pixels.
SLID: str = """() => [...document.querySelector('.run-thread').children].map((row) => row.style.translate)
  .filter((value) => value !== '')"""


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[Runtime]:
    home: Path = tmp_path_factory.mktemp("home")
    (home / "config.toml").write_text(
        "[browser]\nheadless = true\n\n[agent]\nplaybooks = false"
        f'\ngoal_mode = false\n\n[models]\nmain = "{SCRIPTED_MODEL}"\n'
        f'review = "{SCRIPTED_MODEL}"\n\n[memory]\nembed_enabled = false',
        encoding="utf-8",
    )
    patch: pytest.MonkeyPatch = pytest.MonkeyPatch()
    patch.setenv("DOT_HOME", str(home))
    patch.setenv("DOT_CHROME_DIR", str(tmp_path_factory.mktemp("chrome")))
    built: Runtime = await build_runtime(load_config(home / "config.toml"))
    finish: ScriptedTurn = ScriptedTurn(
        text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": ANSWER, "success": True}),)
    )
    await built.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, [finish]))
    try:
        yield built
    finally:
        await close_runtime(built)
        patch.undo()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def served(runtime: Runtime) -> AsyncIterator[tuple[str, RunRecord]]:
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
    while not server.started:
        assert not serving.done(), "the server stopped while starting"
        await asyncio.sleep(0.05)
    try:
        run: RunRecord = await manager.start(
            ASKED, "task", SCRIPTED_MODEL, None, "test", None, None, "standard", None, "yolo", False, ()
        )
        async with asyncio.timeout(30):
            assert (await manager.wait(run.id)).status == "done"
        yield f"http://127.0.0.1:{port}", run
    finally:
        server.should_exit = True
        stopping.set()
        await serving
        await manager.shutdown()


async def _open(browser: Browser, address: str, run: RunRecord, touch: bool) -> tuple[BrowserContext, Page]:
    context: BrowserContext = await browser.new_context(
        viewport={"width": 390, "height": 844} if touch else {"width": 1280, "height": 900},
        is_mobile=touch,
        has_touch=touch,
        color_scheme="dark",
        reduced_motion="reduce",
    )
    page: Page = await context.new_page()
    await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
    await page.goto(ui_url("127.0.0.1", int(address.rpartition(":")[2]), TOKEN))
    await page.goto(f"{address}/#/runs/{run.id}")
    await expect(page.locator(".timeline article.answer")).to_be_visible(timeout=15000)
    return context, page


async def _box(node: Locator) -> dict[str, float]:
    box = await node.bounding_box()
    assert box is not None
    return {"top": box["y"], "bottom": box["y"] + box["height"], "left": box["x"], "right": box["x"] + box["width"]}


async def test_a_held_message_stands_sharp_between_its_reactions_and_its_menu(
    served: tuple[str, RunRecord], tmp_path: Path
) -> None:
    address, run = served
    async with async_playwright() as playwright:
        browser: Browser = await playwright.webkit.launch()
        try:
            context, page = await _open(browser, address, run, True)
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            answer: Locator = page.locator(".timeline article.answer")
            held: dict[str, float] = await _box(answer)

            await page.evaluate(HOLD, [".timeline article.answer .prose", HOLD_MS])
            sheet: Locator = page.locator("dialog.message-focus")
            await expect(sheet).to_be_visible()
            # The conversation behind dims and blurs.
            blur: str = await sheet.evaluate(
                "(node) => { const style = getComputedStyle(node, '::backdrop');"
                " return style.backdropFilter || style.webkitBackdropFilter || ''; }"
            )
            assert "blur" in blur, blur
            bar: dict[str, float] = await _box(sheet.locator(".sheet-reactions"))
            shown: dict[str, float] = await _box(sheet.locator(".sheet-preview"))
            menu: dict[str, float] = await _box(sheet.locator(".sheet-box"))
            # Reactions over the message, the menu under it, the message where it stood.
            assert bar["bottom"] <= shown["top"] <= shown["bottom"] <= menu["top"], (bar, shown, menu)
            assert abs(shown["top"] - held["top"]) <= 1, (shown, held)
            await expect(sheet.locator(".sheet-preview")).to_contain_text(ANSWER)
            await expect(sheet.locator(".sheet-reaction")).to_have_count(7)
            # The copy is a picture: nothing of it takes a press or is read twice.
            await expect(sheet.locator(".sheet-preview button")).to_have_count(0)
            assert await sheet.locator(".sheet-preview").get_attribute("aria-hidden") == "true"
            first = await sheet.get_by_role("button", name="Good").bounding_box()
            assert first is not None and first["width"] >= 44, first
            assert bar["right"] <= 390, bar
            await page.screenshot(path=str(tmp_path / "phone-answer-held.png"))

            # "What each reaction does" lists them with their words, in the menu's place, and a pick stands.
            more: Locator = sheet.get_by_role("button", name="What each reaction does")
            await more.click()
            await expect(more).to_have_attribute("aria-expanded", "true")
            await expect(sheet.locator(".sheet-meanings .sheet-action")).to_have_count(7)
            await expect(sheet.locator(".sheet-box")).to_contain_text("Hold on")
            box: dict[str, float] = await _box(sheet.locator(".sheet-box"))
            assert box["bottom"] <= 844, box
            await page.screenshot(path=str(tmp_path / "phone-answer-meanings.png"))
            await sheet.locator(".sheet-meanings").get_by_role("button", name="Love it").click()
            await expect(sheet).to_have_count(0)
            await expect(answer.get_by_role("button", name="Love it", pressed=True)).to_be_attached()

            # Your message: no reactions, its menu at its own side, the copy where it stood.
            mine: dict[str, float] = await _box(page.locator(".user-message .bubble.user"))
            await page.evaluate(HOLD, [".user-message .bubble.user", HOLD_MS])
            await expect(sheet).to_be_visible()
            await expect(sheet.locator(".sheet-reactions")).to_have_count(0)
            labels: list[str] = await sheet.locator(".sheet-action").all_inner_texts()
            assert labels == ["Copy the message", "Select text", "Quote the message", "Edit from here"], labels
            menu = await _box(sheet.locator(".sheet-box"))
            assert abs(menu["right"] - mine["right"]) <= 2, (menu, mine)
            await page.screenshot(path=str(tmp_path / "phone-mine-held.png"))
            # A press on the dim closes it.
            await page.mouse.click(20, 820)
            await expect(sheet).to_have_count(0)
            assert errors == []
            await context.close()
        finally:
            await browser.close()


async def test_a_drag_to_the_left_shows_when_each_message_was_written(
    served: tuple[str, RunRecord], tmp_path: Path
) -> None:
    address, run = served
    async with async_playwright() as playwright:
        browser: Browser = await playwright.webkit.launch()
        try:
            context, page = await _open(browser, address, run, True)
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            mine: Locator = page.locator(".user-message .bubble.user")
            before: dict[str, float] = await _box(mine)

            # Held down after a drag to the left: every row slides, a time beside each message.
            await page.evaluate(DRAG, [".timeline article.answer .prose", LEFT, False])
            times: Locator = page.locator(".reveal-times .reveal-time")
            await expect(times).to_have_count(2)
            for words in await times.all_inner_texts():
                assert re.fullmatch(r"\d\d[:.]\d\d", words), words
            slid: dict[str, float] = await _box(mine)
            assert 50 <= before["left"] - slid["left"] <= 80, (before, slid)
            column: dict[str, float] = await _box(times.first)
            assert slid["right"] <= column["left"] and column["right"] <= 390, (slid, column)
            # The times are for the eye: the messages' own feet keep them for VoiceOver.
            assert await page.locator(".reveal-times").get_attribute("aria-hidden") == "true"
            await page.screenshot(path=str(tmp_path / "phone-times.png"))

            # Let go: the rows are back and the column is gone; no hold's sheet opened on the way.
            await page.evaluate(
                "() => document.querySelector('.timeline article.answer .prose').dispatchEvent(new PointerEvent("
                "'pointerup', { bubbles: true, pointerType: 'touch', pointerId: 9, isPrimary: true }))"
            )
            await expect(page.locator(".reveal-times")).to_have_count(0)
            assert await page.evaluate(SLID) == []
            assert (await _box(mine))["left"] == before["left"]
            await expect(page.locator("dialog.message-focus")).to_have_count(0)

            # A scroll down and a drag to the right show nothing.
            await page.evaluate(DRAG, [".timeline article.answer .prose", [[1, 12], [2, 30], [3, 40]], True])
            await page.evaluate(DRAG, [".timeline article.answer .prose", [[12, 0], [30, 1], [40, 2]], True])
            await expect(page.locator(".reveal-times")).to_have_count(0)
            assert await page.evaluate(SLID) == []
            assert errors == []
            await context.close()

            # A Mac's window shows the time where the pointer rests; a drag of the mouse slides nothing.
            context, page = await _open(browser, address, run, False)
            answer: Locator = page.locator(".timeline article.answer")
            await answer.hover()
            await expect(answer.locator(".answer-foot time.message-time")).to_be_visible()
            await page.screenshot(path=str(tmp_path / "desktop-hover-time.png"))
            middle = await _box(answer)
            await page.mouse.move(middle["left"] + 200, middle["top"] + 10)
            await page.mouse.down()
            await page.mouse.move(middle["left"] + 60, middle["top"] + 12, steps=6)
            await page.mouse.up()
            await expect(page.locator(".reveal-times")).to_have_count(0)
            await context.close()
        finally:
            await browser.close()
