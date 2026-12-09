"""Before its first message the home shows suggestions and one borderless, one-line box. Sending still opens the
chat and its usual composer. The browser test uses a real server with a scripted model, at wide and narrow widths."""

import asyncio
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Literal

import pytest
import pytest_asyncio
from playwright.async_api import Browser, Locator, Page, async_playwright, expect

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
from dotagent.tools.meta import FINISH_TOOL

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

TOKEN: str = "new-chat-composer-only-token"
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
# How far the middle of the box may sit from the middle of the space under the top bar and of the stage, in CSS pixels.
_TOLERANCE_PX: float = 2.0
# The lane the box fills on a computer (--lane-w) and how high it may rest: one line of words and the row of controls
# under it, about 97 px (item 2857), not the 152 px minimum that held it before. It grows as the text wraps.
_LANE_PX: float = 768.0
_MAX_HEIGHT_PX: float = 120.0
_SIDES: tuple[str, ...] = ("Top", "Right", "Bottom", "Left")
# What a new chat's page may show beside its box: the page's own wrappers, and its title for a screen reader.
_VISIBLE_OUTSIDE_THE_BOX: str = """() => {
  const keep = new Set(["home", "home-start", "composer-stack"]);
  const shown = (element) => {
    const box = element.getBoundingClientRect();
    return box.width > 0 && box.height > 0 && getComputedStyle(element).visibility !== "hidden";
  };
  return [...document.querySelectorAll("main.page *")]
    .filter((element) => !element.closest(".composer, .chat-starters"))
    .filter((element) => ![...element.classList].some((name) => keep.has(name)))
    .filter((element) => !element.classList.contains("visually-hidden") && !element.closest(".visually-hidden"))
    .filter(shown)
    .map((element) => `${element.tagName.toLowerCase()}.${[...element.classList].join(".")}`);
}"""
_SHOTS: tuple[tuple[int, int, Literal["light", "dark"]], ...] = (
    (1280, 800, "light"),
    (1280, 800, "dark"),
    (1700, 1000, "light"),
    (1700, 1000, "dark"),
    (390, 844, "light"),
    (390, 844, "dark"),
)


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[Runtime]:
    """A runtime in a throw-away home on the scripted model, whose turn finishes a run at once."""
    home: Path = tmp_path_factory.mktemp("home")
    (home / "config.toml").write_text(
        f'[browser]\nheadless = true\n\n[models]\nmain = "{SCRIPTED_MODEL}"\n\n[agent]\ngoal_mode = false',
        encoding="utf-8",
    )
    patch: pytest.MonkeyPatch = pytest.MonkeyPatch()
    patch.setenv("DOT_HOME", str(home))
    patch.setenv("DOT_CHROME_DIR", str(tmp_path_factory.mktemp("chrome")))
    built: Runtime = await build_runtime(load_config(home / "config.toml"))
    finish: ScriptedTurn = ScriptedTurn(
        text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "Done.", "success": True}),)
    )
    await built.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, [finish]))
    try:
        yield built
    finally:
        await close_runtime(built)
        patch.undo()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def address(runtime: Runtime) -> AsyncIterator[str]:
    """The address of a real server over the runtime."""
    manager: RunManager = RunManager(runtime)
    try:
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
            yield f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            stopping.set()
            await serving
    finally:
        await manager.shutdown()


async def _open(browser: Browser, address: str, width: int, height: int, scheme: Literal["light", "dark"]) -> Page:
    page: Page = await browser.new_page(
        viewport={"width": width, "height": height}, color_scheme=scheme, reduced_motion="reduce"
    )
    await page.goto(ui_url("127.0.0.1", int(address.rpartition(":")[2]), TOKEN))
    await expect(page.locator(".home .composer")).to_be_visible()
    await expect(page.locator("main.page")).to_have_css("opacity", "1")
    return page


async def _box(locator: Locator) -> dict[str, float]:
    box = await locator.bounding_box()
    assert box is not None, locator
    return box


async def test_an_empty_new_chat_offers_drafts_and_keeps_its_borderless_one_line_composer(
    runtime: Runtime, address: str, tmp_path: Path
) -> None:
    assert await runtime.store.list_thread_summaries(1) == [], "the new chat is empty: no chat exists yet"
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            for width, height, scheme in _SHOTS:
                page: Page = await _open(browser, address, width, height, scheme)
                composer: Locator = page.locator(".home .composer")
                # The box says what its marks open (no `#`: no chat stands behind it), and on a desk the sidebar lists
                # Dot's row alone: no chat is there yet.
                await expect(page.get_by_role("textbox", name="Goal")).to_have_attribute(
                    "title", "Type / for commands and skills, @ for agents, teams, chats, accounts and apps"
                )
                if width > 720:
                    rows: Locator = page.get_by_role("navigation", name="Chats").locator(".side-bot, .side-chat")
                    await expect(rows).to_have_count(1)
                    await expect(rows.first).to_have_attribute("data-bot", "dot")
                # Suggestions, a screen-reader title and the box: no welcome face, greeting or first steps.
                suggestions: Locator = page.get_by_role("region", name="What I can do for you")
                await expect(suggestions).to_be_visible()
                assert 4 <= await suggestions.get_by_role("button").count() <= 6
                await expect(suggestions.get_by_role("button", name="Summarise today's email")).to_have_count(0)
                await expect(page.locator(".home > *")).to_have_count(2)
                await expect(page.locator(".home > .home-start > *:visible")).to_have_count(1)
                await expect(page.locator(".home-start > .composer-stack > *:visible")).to_have_count(2)
                assert await page.evaluate(_VISIBLE_OUTSIDE_THE_BOX) == [], (width, scheme)
                for gone in (
                    ".home-who",
                    ".home-greeting",
                    ".first-chat",
                    ".first-steps",
                    ".home-starters",
                    ".home-now",
                ):
                    await expect(page.locator(gone)).to_have_count(0)
                # No border on any side, whatever the pointer or the focus does to it.
                for state in ("rest", "hover", "focus"):
                    if state == "hover":
                        await composer.hover()
                    if state == "focus":
                        await page.get_by_role("textbox", name="Goal").focus()
                    for side in _SIDES:
                        assert await composer.evaluate(f"(e) => getComputedStyle(e).border{side}Width") == "0px", (
                            width,
                            scheme,
                            state,
                            side,
                        )
                # The size of the box: as wide as the lane and resting one line high, not a tall one.
                box: dict[str, float] = await _box(composer)
                assert box["height"] <= _MAX_HEIGHT_PX, (width, box)
                if width > 720:
                    assert abs(box["width"] - _LANE_PX) <= 1, (width, box)
                else:
                    assert box["width"] >= width - 32, (width, box)
                assert await composer.get_attribute("data-shape") == "expanded"
                # In the middle of the page: across the stage and down the space under the top bar.
                bar = await _box(page.locator(".stagebar"))
                stage = await _box(page.locator(".stage"))
                across: float = box["x"] + box["width"] / 2
                stack = await _box(page.locator(".home .composer-stack"))
                down: float = stack["y"] + stack["height"] / 2
                assert abs(across - (stage["x"] + stage["width"] / 2)) <= _TOLERANCE_PX, (width, across)
                assert abs(down - (bar["y"] + bar["height"] + height) / 2) <= _TOLERANCE_PX, (width, down)
                await page.screenshot(path=str(tmp_path / f"new-chat-{width}-{scheme}.png"))
                if (width, height, scheme) == _SHOTS[0]:
                    await suggestions.get_by_role("button", name="Plan my week").click()
                    await expect(page.get_by_role("textbox", name="Goal")).to_have_value(
                        "Help me make a simple plan for the week. Start by asking what matters most."
                    )
                    await expect(suggestions).to_be_hidden()
                    assert await runtime.store.list_thread_summaries(1) == []
                await page.close()
        finally:
            await browser.close()


async def test_once_the_first_message_is_sent_the_chat_looks_as_it_does_today(
    runtime: Runtime, address: str, tmp_path: Path
) -> None:
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            page: Page = await _open(browser, address, 1280, 800, "light")
            await page.get_by_role("textbox", name="Goal").fill("Say hello.")
            await page.get_by_role("textbox", name="Goal").press("Enter")
            await page.wait_for_url("**/#/runs/*")
            await expect(page.get_by_text("Done.").first).to_be_visible()
            # The chat's own box is the one line with its hairline, the page it was.
            composer: Locator = page.locator("main.page .composer")
            await expect(composer).to_have_count(1)
            assert await composer.evaluate("(e) => getComputedStyle(e).borderTopWidth") == "1px"
            assert await composer.get_attribute("data-shape") == "compact"
            box: dict[str, float] = await _box(composer)
            assert box["width"] / box["height"] > 8, box
            await page.screenshot(path=str(tmp_path / "chat-after-first-message.png"))
            await page.close()
        finally:
            await browser.close()
