"""The sidebar's list of bots (item 2701, as the phone's home): Dot, the group chats and the bots, one line each, a
row's menu with All chats, Hide and Delete…, the Hidden fold, New bot. A chat that works on helpers it delegated (items
198 and 507) shows the live mark on Dot's row and, in Dot's All chats, at its own right; its name for a screen reader
says what it waits for. A group chat's row says where the chats its team leads stand (item 2277). Scripted runs,
served by a real server, wide and on a phone, light and dark. A bot's and a group chat's rows have their menu (item
2326)."""

import asyncio
import re
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Literal

import httpx
import pytest
import pytest_asyncio
from playwright.async_api import Browser, Locator, Page, async_playwright, expect
from sidebar_nav import open_all_chats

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
from dotagent.store.models import AgentRecord, RunRecord, TeamRecord, ThreadRecord

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

TOKEN: str = "side-agents-token"
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_SHELVES: tuple[str, ...] = ("Read the first shelf", "Read the second shelf", "Read the third shelf")
# Long enough for every look below; the run is stopped long before.
_WAIT_COMMAND: str = "sleep 300"
_STEP_WAIT_S: float = 20.0
_RUN_WAIT_S: float = 30.0
_SHOTS: tuple[tuple[int, Literal["light", "dark"]], ...] = (
    (1280, "light"),
    (1280, "dark"),
    (390, "light"),
    (390, "dark"),
)


def _script() -> list[ScriptedTurn]:
    """The model's turns in the order the runs ask for them: the run delegates the three shelves in one turn; two of
    the delegated runs finish at once, whichever asks first, and the third waits in a shell command."""
    delegate: ScriptedTurn = ScriptedTurn(
        text="", calls=tuple(ScriptedCall(tool="delegate", arguments={"goal": shelf}) for shelf in _SHELVES)
    )
    done: ScriptedTurn = ScriptedTurn(
        text="", calls=(ScriptedCall(tool="finish", arguments={"answer": "The shelf is read.", "success": True}),)
    )
    wait: ScriptedTurn = ScriptedTurn(
        text="", calls=(ScriptedCall(tool="shell", arguments={"command": _WAIT_COMMAND}),)
    )
    return [delegate, done, done, wait]


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[Runtime]:
    """A runtime in a throw-away home on the scripted model."""
    home: Path = tmp_path_factory.mktemp("home")
    (home / "config.toml").write_text(
        f'[browser]\nheadless = true\n\n[models]\nmain = "{SCRIPTED_MODEL}"\n\n[agent]\ngoal_mode = false',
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


async def _two_done_one_working(runtime: Runtime, parent_id: str) -> list[RunRecord]:
    """The runs ``parent_id`` delegated, once two of them have ended done and the third has made its first tool call."""
    deadline: float = time.monotonic() + _STEP_WAIT_S
    while time.monotonic() < deadline:
        children: list[RunRecord] = [
            run for run in await runtime.store.list_runs(100, None) if run.parent_run_id == parent_id
        ]
        working: list[RunRecord] = [run for run in children if run.status == "running"]
        if (
            len(children) == len(_SHELVES)
            and [run.status for run in children].count("done") == 2
            and len(working) == 1
            and await runtime.store.events_of_kind(working[0].id, "tool_call", 1)
        ):
            return children
        await asyncio.sleep(0.1)
    raise AssertionError(f"run {parent_id} did not get two delegated runs done and one at work in {_STEP_WAIT_S} s")


async def _open_sidebar(browser: Browser, address: str, width: int, scheme: Literal["light", "dark"]) -> Page:
    page: Page = await browser.new_page(
        viewport={"width": width, "height": 900}, color_scheme=scheme, reduced_motion="reduce"
    )
    host, port = "127.0.0.1", int(address.rpartition(":")[2])
    await page.goto(ui_url(host, port, TOKEN))
    if width < 860:
        await page.get_by_role("button", name="Show sidebar").click()
    return page


async def test_the_owners_bots_are_the_sidebars_list_one_line_each_with_a_menu_to_all_chats(
    runtime: Runtime, served: tuple[RunManager, str], tmp_path: Path
) -> None:
    """Items 835, 1327 and 2701: the owner's bots are the sidebar's body, as the phone's home lists them: Dot first,
    then each bot on one line, its drawn face and its name, with nothing at its right while it has no chat; no menu
    button of "Your bots", no message button, and no second line (what it says is its tooltip and its name for a screen
    reader, the role while it has no chat). A bot has no "Show more" and no header while no group chat is there. Its
    row opens its page while it has no chat; its menu has All chats (the bot's chats in the body, with Back), Hide
    (the bot stands under Hidden at the foot, folded, and comes back with Unhide) and Delete…. New bot opens its dialog
    with the way to the ready-made bots; All bots is Settings › Bots. Wide and on a phone, light and dark."""
    _, address = served
    agents: dict[str, str] = {}
    async with httpx.AsyncClient(base_url=address, headers={"Authorization": f"Bearer {TOKEN}"}) as client:
        for name, role in (("Scout", "Looks things up"), ("Competitor Watch", "Watches the competitors' prices")):
            made: httpx.Response = await client.post(
                "/api/agents",
                json={"name": name, "role": role, "instructions": "", "model": "", "effort": None, "approvals": None},
            )
            assert made.status_code == 201, made.text
            agents[name] = made.json()["id"]
        try:
            async with async_playwright() as playwright:
                browser: Browser = await playwright.chromium.launch(
                    channel=runtime.config.browser.channel, headless=True
                )
                try:
                    for width, scheme in _SHOTS:
                        page: Page = await _open_sidebar(browser, address, width, scheme)
                        sidebar: Locator = page.locator("#sidebar")
                        bots: Locator = sidebar.locator(".side-bots .side-bot")
                        await expect(sidebar).to_have_attribute("data-view", "bots")
                        # The head's and the foot's old buttons are gone: the list is the menu, Dot's row the message.
                        await expect(bots.first).to_be_visible()
                        for gone in (
                            ".side-agents-button",
                            ".side-compose",
                            ".side-agent-faces, nav.side-links",
                            ".side-bot-words, .side-bot-line",
                        ):
                            await expect(sidebar.locator(gone)).to_have_count(0)
                        await expect(page.get_by_role("button", name="Your bots", exact=True)).to_have_count(0)
                        await expect(sidebar.locator(".side-foot .side-tool")).to_have_count(2)
                        await expect(sidebar.locator(".side-new-agent")).to_have_count(1)
                        # Dot first (item 1245), then the newest, as neither has worked yet; one line each.
                        await expect(sidebar.locator(".side-bots .side-bot-name")).to_have_text(
                            ["Dot", "Competitor Watch", re.compile(r"^Scout( Two)?$")]
                        )
                        ids: list[str] = await bots.evaluate_all("(rows) => rows.map((row) => row.dataset.bot)")
                        assert ids == ["dot", agents["Competitor Watch"], agents["Scout"]], ids
                        # Each row wears its bot's drawn face (item 2256), not two letters.
                        await expect(sidebar.locator(".side-bots .side-bot-face .avatar")).to_have_count(3)
                        # No group chat and nothing hidden: no header, no fold, and no cap on the bots.
                        await expect(sidebar.locator(".side-bots .side-label")).to_have_count(0)
                        await expect(sidebar.get_by_role("button", name=re.compile(r"^Show \d+ more"))).to_have_count(0)
                        scout: Locator = sidebar.locator(f".side-bots .side-bot[data-bot='{agents['Scout']}']")
                        # What a row says is its tooltip and its name for a screen reader; no chat, no age.
                        await expect(scout).to_have_attribute("title", "Looks things up")
                        await expect(scout).to_have_attribute(
                            "aria-label", re.compile(r"^Scout( Two)?, Looks things up$")
                        )
                        await expect(
                            scout.locator(".side-bot-meta :is(.side-needs, .side-live, .side-age)")
                        ).to_have_count(0)
                        await page.screenshot(
                            path=str(tmp_path / f"agents-{width}-{scheme}.png"), animations="disabled"
                        )
                        # New bot opens its dialog, which leads to the ready-made bots.
                        await sidebar.get_by_role("button", name="New bot", exact=True).click()
                        dialog: Locator = page.get_by_role("dialog")
                        await expect(dialog.get_by_role("link", name="Start from a ready-made bot")).to_have_attribute(
                            "href", "#/settings/agents?ready=bots"
                        )
                        await page.keyboard.press("Escape")
                        await expect(dialog).to_have_count(0)
                        if width < 860:
                            await page.close()
                            continue
                        # A bot with no chat opens its page.
                        watch: Locator = sidebar.locator(
                            f".side-bots .side-bot[data-bot='{agents['Competitor Watch']}']"
                        )
                        await watch.click()
                        await expect(page).to_have_url(f"{address}/#/agents/{agents['Competitor Watch']}")
                        # Its menu has All chats, which swaps the body for the bot's chats under a head, and Back.
                        await scout.hover()
                        await sidebar.get_by_role("button", name="Actions for Scout").click()
                        menu: Locator = page.get_by_role("menu", name="Scout")
                        await expect(menu.get_by_role("menuitem")).to_have_text(["All chats", "Hide", "Delete…"])
                        await menu.get_by_role("menuitem", name="All chats").click()
                        head: Locator = sidebar.locator(".side-scope-head")
                        await expect(head.locator(".side-scope-title")).to_have_text("Scout: all chats")
                        await expect(sidebar).to_have_attribute("data-view", "chats")
                        await expect(sidebar.locator(".side-bots")).to_be_hidden()
                        await head.get_by_role("button", name="Back to the bots").click()
                        await expect(head).to_be_hidden()
                        await expect(sidebar).to_have_attribute("data-view", "bots")
                        await expect(scout).to_be_focused()
                        # Hide takes the bot to the Hidden fold at the foot, folded; Unhide brings it back.
                        await scout.hover()
                        await sidebar.get_by_role("button", name="Actions for Scout").click()
                        await menu.get_by_role("menuitem", name="Hide").click()
                        fold: Locator = sidebar.get_by_role("button", name="Hidden 1")
                        await expect(fold).to_have_attribute("aria-expanded", "false")
                        await expect(scout).to_have_count(0)
                        await fold.click()
                        await expect(fold).to_have_attribute("aria-expanded", "true")
                        await expect(scout).to_be_visible()
                        await scout.hover()
                        await sidebar.get_by_role("button", name="Actions for Scout").click()
                        await menu.get_by_role("menuitem", name="Unhide").click()
                        await expect(sidebar.get_by_role("button", name=re.compile(r"^Hidden"))).to_have_count(0)
                        await expect(scout).to_be_visible()
                        # All bots is Settings › Bots (item 1336): the sidebar is the settings' nav while it is open,
                        # with Bots its marked row, and Back to chats gives the bots' list back.
                        await page.goto(f"{address}/#/settings/agents")
                        settings: Locator = page.get_by_role("navigation", name="Settings")
                        await expect(settings.locator("[aria-current='page'] .snav-label")).to_have_text("Bots")
                        await settings.get_by_role("link", name="Back to chats").click()
                        await expect(sidebar).to_have_attribute("data-view", "bots")
                        # A bot renamed from a page shows its new name at once, on its row.
                        await page.evaluate(
                            "async (id) => { const { api } = await import('/js/api.js');"
                            " await api.put(`/agents/${id}`, { name: 'Scout Two', role: 'Looks things up',"
                            " instructions: '', model: '', effort: null, approvals: null }); }",
                            agents["Scout"],
                        )
                        async with page.expect_response(re.compile(r"/api/agents$")):
                            await page.evaluate("() => window.dispatchEvent(new CustomEvent('dot:agents-changed'))")
                        await expect(scout.locator(".side-bot-name")).to_have_text("Scout Two")
                        await page.close()
                    # A bot deleted from its page leaves the list at once; Dot stays (item 1245).
                    page = await _open_sidebar(browser, address, 1280, "light")
                    for agent_id in agents.values():
                        await page.evaluate(
                            "async (id) => { const { api } = await import('/js/api.js');"
                            " await api.del(`/agents/${id}`); }",
                            agent_id,
                        )
                    agents.clear()
                    async with page.expect_response(re.compile(r"/api/agents$")):
                        await page.evaluate("() => window.dispatchEvent(new CustomEvent('dot:agents-changed'))")
                    await expect(page.locator("#sidebar .side-bots .side-bot-name")).to_have_text(["Dot"])
                    await page.close()
                finally:
                    await browser.close()
        finally:
            for agent_id in agents.values():
                await client.delete(f"/api/agents/{agent_id}")


async def test_the_side_menu_shows_every_agent_of_a_run_on_the_chats_row(
    runtime: Runtime, served: tuple[RunManager, str], tmp_path: Path
) -> None:
    """Items 198, 507 and 2701: while a run works on one helper of those it delegated, Dot's row on the list of bots
    shows the live mark, and in Dot's All chats the chat stands among its days with the live mark at its right and no
    count of helpers; its name for a screen reader says it waits for the helper, and nothing hangs under it."""
    manager, address = served
    run: RunRecord = await manager.start(
        "Read the shelves", "task", SCRIPTED_MODEL, None, "test", None, None, "standard", None, "yolo", False, ()
    )
    delegated: list[RunRecord] = await _two_done_one_working(runtime, run.id)
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            for width, scheme in _SHOTS:
                page: Page = await _open_sidebar(browser, address, width, scheme)
                # The bots' list says it at Dot's row: the live mark, no age, and the row's tooltip says Working….
                dot: Locator = page.locator("#sidebar .side-bots .side-bot[data-bot='dot']")
                await expect(dot).to_have_attribute("data-state", "working")
                await expect(dot.locator(".side-bot-meta .side-live")).to_have_count(1)
                await expect(dot).to_have_attribute("title", "Working…")
                await page.screenshot(path=str(tmp_path / f"agents-bots-{width}-{scheme}.png"))
                await open_all_chats(page)
                # The run's chat stands among Dot's days (item 202); while its run waits on the one helper still at work
                # the row says so in its name in place of the count of every run it delegated (item 2010), and
                # nothing hangs under it.
                chat: Locator = page.locator("#sidebar .side-chat").filter(has_text="Read the shelves")
                await expect(chat).to_have_count(1)
                row: Locator = chat.locator("> .side-run")
                await expect(row.locator(".side-chat-meta .side-live")).to_have_count(1)
                await expect(row.locator(".side-helpers")).to_have_count(0)
                await expect(chat.locator(".side-children")).to_have_count(0)
                assert "Waiting for 1 helper…" in (await row.get_attribute("aria-label") or "")
                await page.screenshot(path=str(tmp_path / f"agents-{width}-{scheme}.png"))
                await page.close()
        finally:
            await browser.close()
    manager.cancel(run.id)
    async with asyncio.timeout(_RUN_WAIT_S):
        for record in (run, *delegated):
            ended: RunRecord = await manager.wait(record.id)
            assert ended.status in ("done", "cancelled"), ended


async def test_a_group_chats_row_says_where_the_chats_its_team_leads_stand(
    runtime: Runtime, served: tuple[RunManager, str], tmp_path: Path
) -> None:
    """Items 2277 and 2701: a team's row said its name and what it is for whatever its chats did. A chat the team leads
    that works makes the row show the live mark at its right (its tooltip says Working…), and Dot's row does not; ended,
    the row shows the age of the chat and the unread dot, its tooltip and its name for a screen reader say the chat's
    last words, and the header "Group chats" is over it. The run is written in the store: no model is asked."""
    _, address = served
    scribe: AgentRecord = await runtime.store.create_agent(
        "Scribe", "Writes the weekly note", "", SCRIPTED_MODEL, None, None, (), None, None
    )
    team: TeamRecord = await runtime.store.create_team("Desk", "Plans the launch", [scribe.id], None)
    chat: ThreadRecord = await runtime.store.create_thread("Plan the launch", "ui", team.id)
    run: RunRecord = await runtime.store.create_run(
        chat.id, "Plan the launch", "task", SCRIPTED_MODEL, None, "ui", "medium", "standard", None, "yolo", False,
        None, None,
    )  # fmt: skip
    assert await runtime.store.set_run_status(run.id, "running")
    try:
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
            try:
                for width, scheme in _SHOTS[::2]:
                    page: Page = await _open_sidebar(browser, address, width, scheme)
                    row: Locator = page.locator(f".side-bots .side-team[data-team='{team.id}']")
                    await expect(row).to_have_attribute("data-state", "working")
                    await expect(row).to_have_attribute("title", "Working…")
                    await expect(row.locator(".side-bot-meta .side-live")).to_have_count(1)
                    await expect(row.locator(".side-bot-meta .side-age")).to_have_count(0)
                    await expect(page.locator("#sidebar .side-bots .side-label")).to_have_text(["Group chats", "Bots"])
                    # The chat is the team's: Dot's row does not say Working for it.
                    await expect(page.locator(".side-bots .side-bot[data-bot='dot']")).to_have_attribute(
                        "data-state", "rest"
                    )
                    await page.screenshot(path=str(tmp_path / f"team-working-{width}-{scheme}.png"))
                    await page.close()
                assert await runtime.store.finish_run(run.id, "done", "The launch plan is in plan.md.")
                page = await _open_sidebar(browser, address, 1280, "light")
                row = page.locator(f".side-bots .side-team[data-team='{team.id}']")
                await expect(row).to_have_attribute("data-state", "rest")
                await expect(row).to_have_attribute("title", "The launch plan is in plan.md.")
                await expect(row).to_have_attribute("aria-label", "Desk, The launch plan is in plan.md., unread")
                await expect(row.locator(".side-bot-meta .side-live")).to_have_count(0)
                await expect(row.locator(".side-bot-meta .side-age")).to_have_count(1)
                await expect(row.locator(".side-bot-unread")).to_have_count(1)
                await page.screenshot(path=str(tmp_path / "team-rest-1280-light.png"))
                await page.close()
            finally:
                await browser.close()
    finally:
        await runtime.store.finish_run(run.id, "cancelled", "")
        await runtime.store.delete_threads([chat.id])
        await runtime.store.delete_team(team.id)
        await runtime.store.delete_agent(scribe.id)


async def test_a_bots_and_a_group_chats_row_have_their_menu(
    runtime: Runtime, served: tuple[RunManager, str], tmp_path: Path
) -> None:
    """Items 2326 and 2701: holding a group chat's row showed nothing, and a bot's row had no menu either. A
    right-click, the context-menu key and the row's "…" open it: a group chat's Mark read while one of its chats is
    unread, All chats, Group settings to its page and Remove… with its page's confirmation; a bot's Delete… with its
    page's; Dot's has All chats and Watch the Mac (to its page) with nothing unread. The open group chat's row is the
    marked one. Wide and on a phone, light and dark."""
    _, address = served
    scribe: AgentRecord = await runtime.store.create_agent(
        "Scribe", "Writes the weekly note", "", SCRIPTED_MODEL, None, None, (), None, None
    )
    team: TeamRecord = await runtime.store.create_team("Desk", "Plans the launch", [scribe.id], None)
    chat: ThreadRecord = await runtime.store.create_thread("Plan the launch", "ui", team.id)
    run: RunRecord = await runtime.store.create_run(
        chat.id, "Plan the launch", "task", SCRIPTED_MODEL, None, "ui", "medium", "standard", None, "yolo", False,
        None, None, None,
    )  # fmt: skip
    assert await runtime.store.finish_run(run.id, "done", "The launch plan is in plan.md.")
    # The module's daemon keeps the chats of the tests before this one: Dot's are read, so that it has nothing unread.
    for each in await runtime.store.list_threads(1000):
        if each.id != chat.id:
            await runtime.store.see_thread(each.id, True)
    try:
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
            try:
                for width, scheme in _SHOTS[1:3]:
                    page: Page = await _open_sidebar(browser, address, width, scheme)
                    row: Locator = page.locator(f".side-bots .side-team[data-team='{team.id}']")
                    await row.click(button="right")
                    menu: Locator = page.get_by_role("menu", name="Desk")
                    await expect(menu.get_by_role("menuitem")).to_have_text(
                        ["Mark read", "All chats", "Group settings", "Remove…"]
                    )
                    await page.screenshot(path=str(tmp_path / f"team-menu-{width}-{scheme}.png"))
                    await expect(menu.get_by_role("menuitem").first).to_be_focused()
                    await page.keyboard.press("Escape")
                    await expect(menu).to_have_count(0)
                    await expect(row).to_be_focused()
                    await page.close()
                page = await _open_sidebar(browser, address, 1280, "light")
                row = page.locator(f".side-bots .side-team[data-team='{team.id}']")
                await row.click(button="right")
                menu = page.get_by_role("menu", name="Desk")
                await menu.get_by_role("menuitem", name="Mark read").click()
                await expect(row.locator(".side-bot-unread")).to_have_count(0)
                # Dot with nothing unread has All chats and Watch the Mac (the foot's button until item 2701).
                await page.locator(".side-bots .side-bot[data-bot='dot']").click(button="right")
                dots: Locator = page.get_by_role("menu", name="Dot")
                await expect(dots.get_by_role("menuitem")).to_have_text(["All chats", "Watch the Mac"])
                await dots.get_by_role("menuitem", name="Watch the Mac").click()
                await expect(page).to_have_url(f"{address}/#/watch")
                # The context-menu key opens a group chat's from the focused row, with nothing unread now.
                await row.focus()
                await page.keyboard.press("ContextMenu")
                await expect(menu.get_by_role("menuitem")).to_have_text(["All chats", "Group settings", "Remove…"])
                await menu.get_by_role("menuitem", name="Group settings").click()
                await expect(page).to_have_url(f"{address}/#/teams/{team.id}")
                await expect(row).to_have_attribute("aria-current", "page")
                # The row's "…", where the pointer rests, removes the team as its page does, and its page gives way.
                await row.hover()
                await page.get_by_role("button", name="Actions for Desk").click()
                await menu.get_by_role("menuitem", name="Remove…").click()
                dialog: Locator = page.get_by_role("dialog")
                await expect(dialog).to_contain_text("Remove Desk?")
                await dialog.get_by_role("button", name="Remove").click()
                await expect(page).to_have_url(f"{address}/#/settings/agents")
                await page.get_by_role("navigation", name="Settings").get_by_role("link", name="Back to chats").click()
                await expect(page.locator(f".side-bots .side-team[data-team='{team.id}']")).to_have_count(0)
                assert [each.id for each in await runtime.store.list_teams()] == []
                bot: Locator = page.locator(f".side-bots .side-bot[data-bot='{scribe.id}']")
                await bot.click(button="right")
                await page.get_by_role("menu", name="Scribe").get_by_role("menuitem", name="Delete…").click()
                await expect(dialog).to_contain_text("Delete Scribe?")
                await dialog.get_by_role("button", name="Delete").click()
                await expect(bot).to_have_count(0)
                assert scribe.id not in [each.id for each in await runtime.store.list_agents()]
                await page.close()
            finally:
                await browser.close()
    finally:
        await runtime.store.delete_threads([chat.id])
        if team.id in [each.id for each in await runtime.store.list_teams()]:
            await runtime.store.delete_team(team.id)
        if scribe.id in [each.id for each in await runtime.store.list_agents()]:
            await runtime.store.delete_agent(scribe.id)
