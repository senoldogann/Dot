"""A held message on a phone (item 2449). Holding Dot's answer dims and blurs the conversation, keeps the answer sharp
where it was, floats its reactions over it and puts its menu under it; "What each reaction does" lists them with their
words, and a pick stands under the answer. Holding your message shows no reactions, its menu at its own side. A real
server on a scripted model, in WebKit."""

import asyncio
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
