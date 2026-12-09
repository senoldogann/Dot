"""The side panel of a run as one card of sections (item 2173): the recap, the plan with its steps done in its head, the
Lineage, the changes, the agent, the facts and the cost folded under More (item 544), and the rest, in the order a
viewer chose; the checklist of its head shows or hides each one, with Reset to default, and a section's grip moves it
(a drag, or the arrow keys), both kept for the next page. Beside the conversation the panel slides in and out, at once
under reduced motion (item 220). A scripted run with a plan, served by a real server, beside the conversation and as a
drawer on a phone, light and dark."""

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
from dotagent.store.models import EventRecord, RunRecord, ThreadRecord
from dotagent.tools.meta import UPDATE_PLAN_TOOL

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

TOKEN: str = "side-panel-token"
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_STEPS: tuple[str, ...] = ("Read the brief", "Draft the outline", "Write the summary")
# Long enough for every look below; the run is stopped long before.
_WAIT_COMMAND: str = "sleep 300"
_STEP_WAIT_S: float = 20.0
_RUN_WAIT_S: float = 30.0
# The titles of the sections the panel shows, in order.
_SHOWN_TITLES: str = (
    "() => [...document.querySelectorAll('.inspector-group:not([hidden]) .panel-section-title')]"
    ".filter((node) => node.checkVisibility()).map((node) => node.textContent.trim())"
)
# Whether the panel is leaving, whether it is hidden, and whether the conversation keeps room for it.
_PANEL_STATE: str = (
    "() => [document.querySelector('.inspector').dataset.leaving ?? '', document.querySelector('.inspector').hidden,"
    " document.querySelector('.run-layout').dataset.inspector]"
)
_SHOTS: tuple[tuple[int, Literal["light", "dark"]], ...] = (
    (1280, "light"),
    (1280, "dark"),
    (390, "light"),
    (390, "dark"),
)
# Where the panel stands beside the conversation (item 238): as far from the window's right edge as from the top bar;
# the conversation keeps its reading width (--lane-w).
_EDGE_PX: float = 12.0
_LANE_PX: float = 768.0
# The panel's box and the conversation's, and the width of the window's content, without a scroll bar.
_PLACES: str = (
    "() => [document.querySelector('.inspector').getBoundingClientRect().toJSON(),"
    " document.querySelector('.run-main').getBoundingClientRect().toJSON(), document.documentElement.clientWidth]"
)


def _at(titles: list[str], name: str) -> int:
    """Where the section whose title begins with ``name`` stands among ``titles`` (a Lineage's says how many run)."""
    return next(index for index, title in enumerate(titles) if title.startswith(name))


def _turn(*calls: ScriptedCall) -> ScriptedTurn:
    return ScriptedTurn(text="", calls=calls)


def _script() -> list[ScriptedTurn]:
    """The model's turns: a plan of three steps, the first done, then a wait in a shell command."""
    plan: ScriptedTurn = _turn(
        ScriptedCall(
            tool=UPDATE_PLAN_TOOL,
            arguments={
                "steps": [
                    {"text": _STEPS[0], "status": "done", "evidence": "brief.md read"},
                    {"text": _STEPS[1], "status": "in_progress"},
                    {"text": _STEPS[2], "status": "pending"},
                ]
            },
        )
    )
    return [plan, _turn(ScriptedCall(tool="shell", arguments={"command": _WAIT_COMMAND}))]


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[Runtime]:
    """A runtime in a throw-away home on the scripted model."""
    home: Path = tmp_path_factory.mktemp("home")
    # Developer mode on (item 3020): the test reads the technical controls as they were before the switch.
    (home / "config.toml").write_text(
        f'[browser]\nheadless = true\n\n[models]\nmain = "{SCRIPTED_MODEL}"\n\n[agent]\ngoal_mode = false'
        "\n\n[assistant]\ndeveloper_mode = true",
        encoding="utf-8",
    )
    patch: pytest.MonkeyPatch = pytest.MonkeyPatch()
    patch.setenv("DOT_HOME", str(home))
    patch.setenv("DOT_CHROME_DIR", str(tmp_path_factory.mktemp("chrome")))
    built: Runtime = await build_runtime(load_config(home / "config.toml"))
    await built.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, _script()))
    try:
        yield built
    finally:
        await close_runtime(built)
        patch.undo()


@pytest_asyncio.fixture(loop_scope="module")
async def served(runtime: Runtime) -> AsyncIterator[tuple[RunManager, str]]:
    """The run manager and the address of a real server over it."""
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
            yield manager, f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            stopping.set()
            await serving
    finally:
        await manager.shutdown()


async def _tool_calls(runtime: Runtime, run_id: str, count: int) -> None:
    """Wait until the run has made ``count`` tool calls: its turns of the script are spent."""
    deadline: float = time.monotonic() + _STEP_WAIT_S
    while time.monotonic() < deadline:
        calls: list[EventRecord] = await runtime.store.events_of_kind(run_id, "tool_call", count)
        if len(calls) >= count:
            return
        await asyncio.sleep(0.1)
    raise AssertionError(f"run {run_id} made fewer than {count} tool calls in {_STEP_WAIT_S} s")


async def _open_panel(
    browser: Browser, address: str, run_id: str, width: int, scheme: Literal["light", "dark"]
) -> Page:
    """The run's page with its side panel shown: beside the conversation, or as the drawer on a phone."""
    page: Page = await browser.new_page(
        viewport={"width": width, "height": 900}, color_scheme=scheme, reduced_motion="reduce"
    )
    host, port = "127.0.0.1", int(address.rpartition(":")[2])
    await page.goto(ui_url(host, port, TOKEN))
    await page.evaluate("localStorage.setItem('dot.inspector', 'on')")
    await page.goto(f"{address}/#/runs/{run_id}")
    if width < 960:
        await page.get_by_role("button", name="Task details").click()
    await expect(page.locator(".inspector")).to_be_visible()
    return page


async def _shoot(page: Page, path: Path) -> None:
    """A screenshot with the page's entrance played out: while the page fades in, it holds the drawer under the top
    bar."""
    await page.screenshot(path=str(path), animations="disabled")


async def test_the_side_panel_is_one_card_of_sections_the_viewer_shows_hides_and_moves_wide_and_on_a_phone(
    runtime: Runtime, served: tuple[RunManager, str], tmp_path: Path
) -> None:
    manager, address = served
    run: RunRecord = await manager.start(
        "Summarise the brief", "task", SCRIPTED_MODEL, None, "test", None, None, "standard", None, "yolo", False, ()
    )
    await _tool_calls(runtime, run.id, 2)
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            for index, (width, scheme) in enumerate(_SHOTS):
                page: Page = await _open_panel(browser, address, run.id, width, scheme)
                panel: Locator = page.locator(".inspector")
                # One card, no tabs (item 2173): a head with the panel's name and its checklist over the sections.
                await expect(panel.get_by_role("tablist")).to_have_count(0)
                await expect(panel.locator(".inspector-title")).to_have_text("Details")
                # The sections in the order a viewer who chose nothing sees them, the plan's steps done in its head;
                # the run used no skill and no MCP server, so Skills & MCP stays out of sight (item 546).
                titles: list[str] = await page.evaluate(_SHOWN_TITLES)
                # The chat's own Show steps leads the panel (item 2103).
                assert titles[0] == "Messages", titles
                for first, then in (("Recap", "Plan"), ("Plan", "Lineage"), ("Lineage", "Changes"), ("Bot", "More")):
                    assert _at(titles, first) < _at(titles, then), titles
                assert "Skills & connected apps" not in titles, titles
                await expect(panel.locator("#panel-run-skills")).to_be_hidden()
                await expect(panel.locator("[data-section='plan'] .panel-summary")).to_have_text("1/3")
                for step in _STEPS:
                    await expect(panel.locator("#panel-run-plan")).to_contain_text(step)
                # The sections scroll as one under the panel's head.
                scrolling: Locator = panel.locator(".inspector-body")
                assert await scrolling.evaluate("(body) => getComputedStyle(body).overflowY") == "auto"
                more: Locator = panel.get_by_role("button", name="More")
                if index == 0:
                    await expect(more).to_have_attribute("aria-expanded", "false")
                    await expect(panel.get_by_label("Details", exact=True)).to_be_hidden()
                if await more.get_attribute("aria-expanded") == "false":
                    await more.click()
                # The facts under More: the run's state, its id among them.
                facts: Locator = panel.locator(".run-more").get_by_label("Details", exact=True)
                await expect(facts).to_contain_text("running")
                await expect(facts).to_contain_text("Task ID")
                bill: Locator = panel.get_by_label("Cost of this task")
                await expect(bill).to_be_visible()
                await expect(bill).to_contain_text("Usage in")
                # More says nothing over itself when no set-up warns.
                summary: Locator = panel.locator(
                    "[data-section='more'] > .panel-section > .panel-section-head > .panel-summary"
                )
                assert await summary.evaluate("(node) => node.textContent") == ""
                # The run has opened no page in a browser: Dot's computer says so in the shape of a screen (the section
                # stands in the panel once the run holds its browser or took a screenshot).
                computer: Locator = panel.locator("[data-section='computer'] section.computer")
                await expect(computer.locator(".computer-empty")).to_have_attribute("data-state", "no-page")
                await expect(computer.locator(".computer-empty-title")).to_have_text("No page yet")
                # The drawer has its own way out; beside the conversation, the header's button closes the panel.
                close: Locator = panel.get_by_role("button", name="Close the details")
                if width < 960:
                    await expect(close).to_be_visible()
                else:
                    await expect(close).to_be_hidden()
                await _shoot(page, tmp_path / f"panel-{width}-{scheme}.png")
                # The checklist: a check by each section shown, the Mac's screen off at first; a section unchecked
                # leaves the panel at once, the list staying open, and stays out on the next page.
                await panel.get_by_role("button", name="Show in details").click()
                checklist: Locator = page.get_by_role("menu", name="Show in details")
                await expect(checklist).to_be_visible()
                recap_check: Locator = checklist.get_by_role("menuitemcheckbox", name="Recap")
                await expect(recap_check).to_have_attribute("aria-checked", "true")
                await expect(checklist.get_by_role("menuitemcheckbox", name="The Mac's screen")).to_have_attribute(
                    "aria-checked", "false"
                )
                await _shoot(page, tmp_path / f"panel-checklist-{width}-{scheme}.png")
                await recap_check.click()
                await expect(recap_check).to_have_attribute("aria-checked", "false")
                await expect(checklist).to_be_visible()
                await expect(panel.locator("[data-section='recap']")).to_be_hidden()
                await page.keyboard.press("Escape")
                await expect(checklist).to_be_hidden()
                await page.reload()
                if width < 960:
                    await page.get_by_role("button", name="Task details").click()
                await expect(panel.locator("[data-section='plan']")).to_be_visible()
                await expect(panel.locator("[data-section='recap']")).to_be_hidden()
                # Reset to default brings it back and closes the list.
                await panel.get_by_role("button", name="Show in details").click()
                await checklist.get_by_role("menuitem", name="Reset to default").click()
                await expect(checklist).to_be_hidden()
                await expect(panel.locator("[data-section='recap']")).to_be_visible()
                if index == 0:
                    # A grip moves its section: the arrow keys move it past the one above, kept for the next page.
                    plan_grip: Locator = panel.get_by_role("button", name="Move Plan")
                    await plan_grip.focus()
                    await page.keyboard.press("ArrowUp")
                    await expect(plan_grip).to_be_focused()
                    titles = await page.evaluate(_SHOWN_TITLES)
                    assert _at(titles, "Plan") < _at(titles, "Recap"), titles
                    # A drag of the Lineage's grip to the top of the panel puts it first.
                    lineage_grip: Locator = panel.get_by_role("button", name="Move Lineage")
                    await panel.locator("[data-section='lineage']").hover()
                    grip_box = await lineage_grip.bounding_box()
                    list_box = await panel.locator(".inspector-list").bounding_box()
                    assert grip_box is not None and list_box is not None
                    await page.mouse.move(grip_box["x"] + 4, grip_box["y"] + 4)
                    await page.mouse.down()
                    await page.mouse.move(grip_box["x"] + 4, list_box["y"] + 2, steps=8)
                    await expect(panel.locator(".inspector-drop")).to_be_visible()
                    await page.mouse.up()
                    await expect(panel.locator(".inspector-drop")).to_be_hidden()
                    await page.reload()
                    await expect(panel.locator("#panel-run-plan")).to_contain_text(_STEPS[0])
                    titles = await page.evaluate(_SHOWN_TITLES)
                    assert titles[0].startswith("Lineage"), titles
                    assert _at(titles, "Plan") < _at(titles, "Recap"), titles
                    # The Mac's screen, turned on, is asked for live as it comes into sight (item 1322).
                    await panel.get_by_role("button", name="Show in details").click()
                    async with page.expect_request("**/api/screen/live"):
                        await checklist.get_by_role("menuitemcheckbox", name="The Mac's screen").click()
                        await page.keyboard.press("Escape")
                        await panel.locator("[data-section='macScreen']").scroll_into_view_if_needed()
                    await expect(panel.get_by_role("button", name="Pause")).to_be_visible()
                    await panel.get_by_role("button", name="Show in details").click()
                    await checklist.get_by_role("menuitem", name="Reset to default").click()
                await page.close()
        finally:
            await browser.close()
    manager.cancel(run.id)
    async with asyncio.timeout(_RUN_WAIT_S):
        assert (await manager.wait(run.id)).status == "cancelled"


async def _ended_run(runtime: Runtime) -> RunRecord:
    """A chat whose one run is over."""
    thread: ThreadRecord = await runtime.store.create_thread("Read the brief", "test")
    run: RunRecord = await runtime.store.create_run(
        thread.id,
        "Read the brief",
        "task",
        SCRIPTED_MODEL,
        None,
        "test",
        "medium",
        "standard",
        None,
        "yolo",
        False,
        None,
        None,
    )
    await runtime.store.end_run(run.id, "done", "Done.", {"status": "done", "result": "Done.", "needs": ""})
    return run


async def test_the_screenshots_section_folds_away_from_its_title_and_stays_folded_on_the_next_page(
    runtime: Runtime, served: tuple[RunManager, str]
) -> None:
    """The Screenshots under Dot's computer (item 426): there once a tool returned one (item 2173), its title a button
    that folds the section away, and the choice is kept for the next page, wide and on a phone."""
    _, address = served
    # A run that took one screenshot and ended. The script of the module is spent by the tests before this one.
    chat: ThreadRecord = await runtime.store.create_thread("Summarise the brief", "test")
    run: RunRecord = await runtime.store.create_run(
        chat.id,
        "Summarise the brief",
        "task",
        SCRIPTED_MODEL,
        None,
        "test",
        "medium",
        "standard",
        None,
        "yolo",
        False,
        None,
        None,
    )
    await runtime.store.add_event(
        run.id,
        "assistant",
        {"step": 1, "text": "", "thinking": "", "tool_calls": ["screenshot"], "seconds": 0.1, "finish": "tool_calls"},
    )
    await runtime.store.add_event(
        run.id,
        "tool_call",
        {"call_id": "call_1", "tool": "screenshot", "args": {}, "timeout_s": 30.0},
    )
    await runtime.store.add_event(
        run.id,
        "tool_result",
        {
            "call_id": "call_1",
            "tool": "screenshot",
            "ok": True,
            "text": "taken",
            "images": ["shot-1.png"],
            "seconds": 0.1,
            "waited_s": 0.0,
            "summary": "Took a screenshot",
            "kind": "desktop",
            "risk": "low",
            "target": "",
            "site": "",
            "steps": 0,
            "channel": "desktop",
            "tainted": False,
            "flags": [],
            "names_dot": "",
        },
    )
    await runtime.store.end_run(run.id, "done", "Done.", {"status": "done", "result": "Done.", "needs": ""})
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            for width in (1280, 390):
                page: Page = await _open_panel(browser, address, run.id, width, "light")
                panel: Locator = page.locator(".inspector")
                section: Locator = panel.locator(".panel-fold", has_text="Screenshots")
                fold: Locator = section.locator(".panel-fold-toggle")
                body: Locator = section.locator(".panel-section-body")
                await section.scroll_into_view_if_needed()
                # Open the first time, its title a button with its state.
                await expect(fold).to_have_attribute("aria-expanded", "true")
                await expect(body).to_be_visible()
                await fold.click()
                await expect(fold).to_have_attribute("aria-expanded", "false")
                await expect(body).to_be_hidden()
                # Folded, it stays folded on the next page.
                await page.reload()
                if width < 960:
                    await page.get_by_role("button", name="Task details").click()
                await expect(fold).to_have_attribute("aria-expanded", "false")
                await expect(body).to_be_hidden()
                await fold.click()
                await expect(fold).to_have_attribute("aria-expanded", "true")
                await expect(body).to_be_visible()
                await page.close()
        finally:
            await browser.close()


async def _skills_run(runtime: Runtime, count: int) -> RunRecord:
    """A chat whose one run used ``count`` skills and ended: the Skills section lists one row for each."""
    thread: ThreadRecord = await runtime.store.create_thread("Use the skills", "test")
    run: RunRecord = await runtime.store.create_run(
        thread.id,
        "Use the skills",
        "task",
        SCRIPTED_MODEL,
        None,
        "test",
        "medium",
        "standard",
        None,
        "yolo",
        False,
        None,
        None,
    )
    for number in range(count):
        await runtime.store.add_event(
            run.id,
            "tool_call",
            {"call_id": f"call_{number}", "tool": "skill", "args": {"name": f"skill-{number}"}, "timeout_s": 30.0},
        )
        # The panel counts a skill from a call that succeeded, read from its result, which carries what the executor's
        # result does: the timeline reads its pictures.
        await runtime.store.add_event(
            run.id,
            "tool_result",
            {
                "call_id": f"call_{number}",
                "tool": "skill",
                "ok": True,
                "text": "The skill.",
                "images": [],
                "seconds": 0.1,
            },
        )
    await runtime.store.end_run(run.id, "done", "Done.", {"status": "done", "result": "Done.", "needs": ""})
    return run


async def test_every_section_folds_from_its_head_and_stays_folded_in_the_next_chat_and_after_a_reload(
    runtime: Runtime, served: tuple[RunManager, str]
) -> None:
    """Item 2765: the title of a section of the panel is a button that folds its body away (Enter and Space too), its
    summary staying in the head, and the choice is kept for this browser: a reload and another chat find it folded."""
    _, address = served
    first: RunRecord = await _skills_run(runtime, 2)
    second: RunRecord = await _skills_run(runtime, 3)
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            page: Page = await _open_panel(browser, address, first.id, 1280, "light")
            section: Locator = page.locator(".inspector .panel-section", has=page.locator("#panel-run-skills"))
            fold: Locator = section.locator(".panel-fold-toggle")
            body: Locator = section.locator(".panel-section-body")
            await expect(fold).to_have_attribute("aria-expanded", "true")
            await expect(body).to_be_visible()
            await fold.focus()
            await page.keyboard.press("Enter")
            await expect(fold).to_have_attribute("aria-expanded", "false")
            await expect(body).to_be_hidden()
            await expect(section.locator(".panel-summary")).to_have_text("2 skills")
            await page.keyboard.press("Space")
            await expect(fold).to_have_attribute("aria-expanded", "true")
            await fold.click()
            await expect(fold).to_have_attribute("aria-expanded", "false")
            # Folded, it stays folded after a reload and in another chat.
            await page.reload()
            await expect(fold).to_have_attribute("aria-expanded", "false")
            await expect(body).to_be_hidden()
            await page.goto(f"{address}/#/runs/{second.id}")
            await expect(page.locator("#panel-run-skills")).to_have_count(1)
            await expect(fold).to_have_attribute("aria-expanded", "false")
            await expect(body).to_be_hidden()
            await expect(section.locator(".panel-summary")).to_have_text("3 skills")
            await page.close()
        finally:
            await browser.close()


async def test_a_long_list_of_the_panel_shows_five_rows_and_a_show_more_row_that_opens_the_rest_in_place(
    runtime: Runtime, served: tuple[RunManager, str]
) -> None:
    """Item 2765: eight skills show five rows and "Show 3 more", which opens the other three in place and then says
    "Show less"; a list of five has no such row."""
    _, address = served
    long: RunRecord = await _skills_run(runtime, 8)
    short: RunRecord = await _skills_run(runtime, 5)
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            page: Page = await _open_panel(browser, address, long.id, 1280, "light")
            rows: Locator = page.locator("#panel-run-skills .context-row")
            more: Locator = page.locator("#panel-run-skills .panel-more")
            await expect(rows).to_have_count(8)
            await expect(page.locator("#panel-run-skills .context-row:visible")).to_have_count(5)
            await expect(more).to_have_text("Show 3 more")
            await expect(more).to_have_attribute("aria-expanded", "false")
            await more.click()
            await expect(page.locator("#panel-run-skills .context-row:visible")).to_have_count(8)
            await expect(more).to_have_text("Show less")
            await expect(more).to_have_attribute("aria-expanded", "true")
            await more.click()
            await expect(page.locator("#panel-run-skills .context-row:visible")).to_have_count(5)
            await page.goto(f"{address}/#/runs/{short.id}")
            await expect(page.locator("#panel-run-skills .context-row")).to_have_count(5)
            await expect(page.locator("#panel-run-skills .context-row:visible")).to_have_count(5)
            await expect(page.locator("#panel-run-skills .panel-more")).to_be_hidden()
            await page.close()
        finally:
            await browser.close()


async def test_the_side_panel_slides_in_and_out_beside_the_conversation(
    runtime: Runtime, served: tuple[RunManager, str], tmp_path: Path
) -> None:
    """Item 220: beside the conversation the panel slides out before it hides, the conversation keeping its room until
    the slide is over, and slides in as it is shown; under reduced motion it goes and comes at once. A run that has
    ended with no page has no Dot's computer in the panel, wide and on a phone, light and dark."""
    _, address = served
    run: RunRecord = await _ended_run(runtime)
    host, port = "127.0.0.1", int(address.rpartition(":")[2])
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            for motion in ("no-preference", "reduce"):
                page: Page = await browser.new_page(viewport={"width": 1280, "height": 900}, reduced_motion=motion)
                await page.goto(ui_url(host, port, TOKEN))
                await page.evaluate("localStorage.setItem('dot.inspector', 'on')")
                await page.goto(f"{address}/#/runs/{run.id}")
                # A slide long enough to be seen under way, however busy the machine is; set through the CSSOM, as the
                # page's policy turns away a style element.
                await page.evaluate("document.documentElement.style.setProperty('--motion-panel', '2s')")
                panel: Locator = page.locator(".inspector")
                toggle: Locator = page.get_by_role("button", name="Task details")
                await expect(panel).to_be_visible()
                await expect(page.locator(".run-layout")).to_have_attribute("data-inspector", "on")
                await toggle.click()
                if motion == "no-preference":
                    assert await page.evaluate(_PANEL_STATE) == ["true", False, "on"]
                else:
                    assert await page.evaluate(_PANEL_STATE) == ["", True, "off"]
                await expect(panel).to_be_hidden()
                await expect(page.locator(".run-layout")).to_have_attribute("data-inspector", "off")
                await toggle.click()
                await expect(panel).to_be_visible()
                names: list[str] = await panel.evaluate(
                    "node => node.getAnimations().map((each) => each.animationName)"
                )
                assert names == (["inspector-in"] if motion == "no-preference" else []), names
                await page.close()
            for width, scheme in _SHOTS:
                page = await _open_panel(browser, address, run.id, width, scheme)
                # A run that has had no page and took no screenshot has no Dot's computer in the panel (item 2173);
                # the computer's card, with its sizes and its states, comes with a page.
                await expect(page.locator(".inspector [data-section='computer']")).to_be_hidden()
                await expect(page.locator(".inspector section.computer")).to_be_hidden()
                await _shoot(page, tmp_path / f"panel-quiet-{width}-{scheme}.png")
                await page.close()
        finally:
            await browser.close()


async def test_beside_the_conversation_the_panel_stands_at_the_windows_right_edge(
    runtime: Runtime, served: tuple[RunManager, str], tmp_path: Path
) -> None:
    # On a wide window the panel stood in the middle: the run page kept its reading width of 1,240 px (item 238).
    _, address = served
    run: RunRecord = await _ended_run(runtime)
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            for width, scheme in ((1280, "light"), (1920, "dark"), (2560, "light")):
                page: Page = await _open_panel(browser, address, run.id, width, scheme)
                panel, talk, room = await page.evaluate(_PLACES)
                assert room - panel["right"] == pytest.approx(_EDGE_PX, abs=1), (width, room, panel)
                assert talk["width"] <= _LANE_PX + 1 and talk["right"] < panel["left"], (width, talk, panel)
                await _shoot(page, tmp_path / f"panel-edge-{width}-{scheme}.png")
                await page.close()
        finally:
            await browser.close()
