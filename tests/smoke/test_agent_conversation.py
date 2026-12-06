"""An agent is one conversation (item 1233, the owner's word of 2026-11-19 after Grok Bot): its row in the sidebar's
list of bots (item 2701) opens its chat, its page's box goes on in that chat rather than starting a new one each
time, Start fresh in its page's "…" (item 2609) leaves it for an empty one, and its name in the chat's bar opens its
page (item 1234). Dot is one conversation too (items 1245 and 2609): its row opens its main chat, the home's box goes
on in it, and Start fresh under the box leaves it. The "+" makes a new agent, whose conversation opens next, and a
phone lists the agents as rows of the list (item 1259), the chats of each one step in, in its All chats. A real server
on a scripted model, in Chrome."""

import asyncio
import re
import time
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from playwright.async_api import Browser, Locator, Page, Route, async_playwright, expect
from sidebar_nav import back_to_bots, open_all_chats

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

TOKEN: str = "agent-conversation-token"
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_RUN_WAIT_S: float = 60.0
# How long a row of the bots may take to lead where the newest reading of the agents says (see `_opens`).
_ROW_LEADS_WITHIN_S: float = 10.0
_FINISH: ScriptedTurn = ScriptedTurn(
    text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "Done.", "success": True}),)
)
_AGENT: dict[str, object] = {
    "name": "Scout",
    "role": "Finds and checks sources",
    "instructions": "Prefer primary sources.",
    "model": "",
    "effort": None,
    "approvals": "yolo",
    "tools": None,
}


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def served(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[tuple[RunManager, httpx.AsyncClient]]:
    home: Path = tmp_path_factory.mktemp("home")
    (home / "config.toml").write_text(
        '[browser]\nheadless = true\n\n[agent]\ngoal_mode = false\nlessons = "off"\nplaybooks = false\n\n'
        f'[models]\nmain = "{SCRIPTED_MODEL}"'
        "\n\n[memory]\nembed_enabled = false\n",
        encoding="utf-8",
    )
    patch: pytest.MonkeyPatch = pytest.MonkeyPatch()
    patch.setenv("DOT_HOME", str(home))
    patch.setenv("DOT_CHROME_DIR", str(tmp_path_factory.mktemp("chrome")))
    runtime: Runtime = await build_runtime(load_config(home / "config.toml"))
    await runtime.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, [_FINISH] * 16))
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
        async with httpx.AsyncClient(
            base_url=f"http://127.0.0.1:{port}", headers={"Authorization": f"Bearer {TOKEN}"}, timeout=_RUN_WAIT_S
        ) as client:
            yield manager, client
    finally:
        server.should_exit = True
        stopping.set()
        await serving
        await manager.shutdown()
        await close_runtime(runtime)
        patch.undo()


async def _opened(browser: Browser, client: httpx.AsyncClient, route: str) -> Page:
    port: int | None = client.base_url.port
    assert port is not None
    page: Page = await browser.new_page(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
    await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
    await page.goto(ui_url("127.0.0.1", port, TOKEN))
    await page.goto(f"http://127.0.0.1:{port}/#{route}")
    return page


async def _settled(manager: RunManager, run_id: str) -> None:
    async with asyncio.timeout(_RUN_WAIT_S):
        await manager.wait(run_id)


async def _sent_from_page(manager: RunManager, page: Page, words: str) -> str:
    """Send `words` from the agent page's box; the id of the run it started, once it ended."""
    box: Locator = page.get_by_role("textbox", name="Message")
    await box.fill(words)
    await box.press("Enter")
    await page.wait_for_url("**/#/runs/*")
    run_id: str = page.url.rsplit("/", 1)[1]
    await _settled(manager, run_id)
    return run_id


def _bot_row(page: Page, name: str) -> Locator:
    """The row of the bot (or Dot) called `name` in the sidebar's list of bots (item 2701)."""
    return page.locator("#sidebar .side-bot", has=page.locator(".side-bot-name", has_text=re.compile(f"^{name}$")))


async def _entry(page: Page, name: str) -> Locator:
    """A bot's row in the sidebar's list of bots, which this goes back to from an All chats (the list of bots took the
    place of the agents menu of item 1328 in item 2701)."""
    await back_to_bots(page)
    return _bot_row(page, name)


async def _opens(page: Page, name: str, route: str) -> None:
    """Press the bot's row and see where it leads. The sidebar reads the agents again a moment after a run starts or
    ends (the menu that read them as it opened is gone), so a row pressed at once can still lead where the agents were:
    it is pressed again until it leads to `route`."""
    deadline: float = time.monotonic() + _ROW_LEADS_WITHIN_S
    while True:
        await (await _entry(page, name)).click()
        try:
            await expect(page).to_have_url(re.compile(f"#{route}$"), timeout=1_000)
        except AssertionError:
            if time.monotonic() > deadline:
                raise
        else:
            return


async def test_an_agent_is_one_conversation(served: tuple[RunManager, httpx.AsyncClient]) -> None:
    manager, client = served
    made = await client.post("/api/agents", json=_AGENT)
    assert made.status_code == 201, made.text
    agent_id: str = made.json()["id"]
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel="chrome", headless=True)
        try:
            # With no chat yet, its entry opens its page, whose box starts the first chat.
            page: Page = await _opened(browser, client, f"/agents/{agent_id}")
            await _opens(page, "Scout", f"/agents/{agent_id}")
            first: str = await _sent_from_page(manager, page, "Find two sources on the matter")
            thread: str = (await client.get(f"/api/runs/{first}")).json()["run"]["thread_id"]

            # The chat's bar names the agent, a link to its page.
            name: Locator = page.locator(".stage-title a.stage-name-link")
            await expect(name).to_have_text("Scout")
            await expect(name).to_have_attribute("href", f"#/agents/{agent_id}")

            # Its row now opens that chat, and is marked while it is open.
            await _opens(page, "Scout", f"/runs/{first}")
            await expect(await _entry(page, "Scout")).to_have_attribute("aria-current", "page")

            # A message from its page goes on in the same chat, rather than starting a new one.
            await page.goto(page.url.split("#", 1)[0] + f"#/agents/{agent_id}")
            await expect(page.get_by_role("link", name="Open your chat with Scout")).to_have_attribute(
                "href", f"#/runs/{first}"
            )
            second: str = await _sent_from_page(manager, page, "And a third one")
            assert second != first
            assert (await client.get(f"/api/runs/{second}")).json()["run"]["thread_id"] == thread

            # Start fresh in the page's "…" (item 2609) starts the next message afresh, and the row follows the new
            # main chat; the old one stays in the list. There is no New chat.
            await page.goto(page.url.split("#", 1)[0] + f"#/agents/{agent_id}")
            await page.get_by_role("button", name="More for Scout").click()
            await expect(page.get_by_role("menuitem", name="New chat")).to_have_count(0)
            await page.get_by_role("menuitem", name="Start fresh").click()
            await expect(page.get_by_role("link", name="Open your chat with Scout")).to_be_hidden()
            assert thread in [chat["id"] for chat in (await client.get("/api/threads?limit=50")).json()]
            third: str = await _sent_from_page(manager, page, "Something else entirely")
            fresh: str = (await client.get(f"/api/runs/{third}")).json()["run"]["thread_id"]
            assert fresh != thread
            await _opens(page, "Scout", f"/runs/{third}")

            # The main chat deleted from the bot's All chats in the sidebar leaves the agent none (item 2608): the page
            # and the row start afresh rather than go on in a gone chat or an older one.
            await page.goto(page.url.split("#", 1)[0] + f"#/agents/{agent_id}")
            await expect(page.get_by_role("link", name="Open your chat with Scout")).to_have_attribute(
                "href", f"#/runs/{third}"
            )
            await open_all_chats(page, "Scout")
            row: Locator = page.locator(".side-chat").filter(
                has=page.get_by_text("Something else entirely", exact=True)
            )
            await row.hover()
            await row.get_by_role("button", name="More for Something else entirely").click()
            await page.get_by_role("menuitem", name="Delete").click()
            # The agents are read again as the chat goes, so that the row leads to the chat left.
            async with page.expect_response(re.compile(r"/api/agents$")):
                await page.get_by_role("dialog").get_by_role("button", name="Delete").click()
            await expect(page.get_by_role("link", name="Open your chat with Scout")).to_be_hidden()
            await _opens(page, "Scout", f"/agents/{agent_id}")

            # Its conversation's run that ends while you are elsewhere puts the dot of an unread chat on its row
            # (item 1235), and on the chat's own row in its All chats; opening the chat from the bot's row takes the
            # chat's off. With no main chat, its first run makes one.
            more = await client.post("/api/runs", json={"goal": "One more", "agent_id": agent_id})
            assert more.status_code == 201, more.text
            await _settled(manager, more.json()["id"])
            await expect((await _entry(page, "Scout")).locator(".side-bot-unread")).to_have_count(1)
            await open_all_chats(page, "Scout")
            # The new chat's row: the older chat's may keep a mark of its own, its last run having ended as the page
            # was left for the agent's (so the bot's row may keep its dot).
            unread: Locator = page.locator(f'#sidebar a.side-run[href="#/runs/{more.json()["id"]}"] .side-unread')
            await expect(unread).to_have_count(1)
            await _opens(page, "Scout", f"/runs/{more.json()['id']}")
            await open_all_chats(page, "Scout")
            await expect(unread).to_have_count(0)
            await page.close()
        finally:
            await browser.close()


async def _sent_from_home(manager: RunManager, page: Page, words: str) -> str:
    """Send `words` from the home's box; the id of the run it started, once it ended."""
    box: Locator = page.get_by_role("textbox", name="Goal")
    await box.fill(words)
    await box.press("Enter")
    await page.wait_for_url("**/#/runs/*")
    run_id: str = page.url.rsplit("/", 1)[1]
    await _settled(manager, run_id)
    return run_id


async def test_dot_is_one_conversation(served: tuple[RunManager, httpx.AsyncClient]) -> None:
    manager, client = served
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel="chrome", headless=True)
        try:
            page: Page = await _opened(browser, client, "/runs")
            home: str = page.url.split("#", 1)[0] + "#/runs"
            # No button starts a new chat, and none writes to Dot beside the search any more: Dot's row leads the list
            # of bots and opens its one conversation, the home before there is a chat with Dot, the cursor in its box.
            await expect(page.locator("#sidebar").get_by_role("link", name="New chat")).to_have_count(0)
            await expect(page.locator("#sidebar").get_by_role("button", name="Write to Dot")).to_have_count(0)
            await expect(page.locator("#sidebar .side-bot .side-bot-name").first).to_have_text("Dot")
            await _opens(page, "Dot", "/runs")
            await expect(page.get_by_role("textbox", name="Goal")).to_be_focused()
            await expect(page.get_by_role("link", name="Open your chat with Dot")).to_be_hidden()
            first: str = await _sent_from_home(manager, page, "Plan my week")
            thread: str = (await client.get(f"/api/runs/{first}")).json()["run"]["thread_id"]
            await _opens(page, "Dot", f"/runs/{first}")
            await expect(await _entry(page, "Dot")).to_have_attribute("aria-current", "page")

            # The home's next message goes on in Dot's main chat (item 2609), the one the daemon keeps (item 2608), not
            # the chat of the latest activity (item 1350); under the box the way into it says where it goes.
            await page.goto(home)
            await expect(page.get_by_role("link", name="Open your chat with Dot")).to_have_attribute(
                "href", f"#/runs/{first}"
            )
            second: str = await _sent_from_home(manager, page, "And add the gym on Friday")
            assert second != first
            assert (await client.get(f"/api/runs/{second}")).json()["run"]["thread_id"] == thread

            # No New chat (items 1279 and 2609): Start fresh under the box leaves the main chat, which stays in the
            # list, and the next message starts the new one, which Dot's row then leads to.
            await page.goto(home)
            await expect(page.get_by_role("button", name="New chat")).to_have_count(0)
            await page.get_by_role("button", name="Start fresh").click()
            await expect(page.get_by_role("link", name="Open your chat with Dot")).to_be_hidden()
            await expect(page.get_by_role("button", name="Start fresh")).to_be_hidden()
            third: str = await _sent_from_home(manager, page, "Something else entirely")
            assert (await client.get(f"/api/runs/{third}")).json()["run"]["thread_id"] != thread
            assert thread in [chat["id"] for chat in (await client.get("/api/threads?limit=50")).json()]
            await _opens(page, "Dot", f"/runs/{third}")
            await page.close()
        finally:
            await browser.close()


async def test_the_plus_makes_an_agent_and_a_phone_lists_it_as_a_row_of_bots_as_the_mac_does(
    served: tuple[RunManager, httpx.AsyncClient],
) -> None:
    """Items 1259 and 2701: the "+" makes an agent from a face and a name and opens its page, whose box talks to it; on
    a phone, as on a Mac, the sidebar lists it as a row of the bots (its face and name, its age, the unread dot, its
    last words the row's title), its conversation is a chat of its All chats, and its row opens that conversation."""
    manager, client = served
    port: int | None = client.base_url.port
    assert port is not None
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel="chrome", headless=True)
        try:
            context = await browser.new_context(
                viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, reduced_motion="reduce"
            )
            page: Page = await context.new_page()
            await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
            await page.goto(ui_url("127.0.0.1", port, TOKEN))
            await page.get_by_role("button", name="Show sidebar").click()
            await page.get_by_role("button", name="New bot").click()
            dialog: Locator = page.get_by_role("dialog", name="New bot")
            create: Locator = dialog.get_by_role("button", name="Create")
            await expect(create).to_be_disabled()
            await dialog.get_by_role("textbox", name="Name").fill("Quill")
            # Instructions written by hand: Create writes them only when the box is empty (item 2150).
            await dialog.get_by_role("textbox", name="Instructions").fill("Draft short notes.")
            await create.click()
            await page.wait_for_url(re.compile(r".*#/agents/agt_[a-z0-9_]+$"))
            agent_id: str = page.url.rsplit("/", 1)[1]
            started = await client.post("/api/runs", json={"goal": "Draft a short note", "agent_id": agent_id})
            assert started.status_code == 201, started.text
            await _settled(manager, started.json()["id"])

            await page.goto(ui_url("127.0.0.1", port, TOKEN))
            await page.get_by_role("button", name="Show sidebar").click()
            # The bot is a row of the list of bots, one line: its name, and at its right its age and the dot of an
            # unread chat (item 1235); where it stands (its last words) is the row's title and its screen-reader name.
            quill: Locator = _bot_row(page, "Quill")
            await expect(quill).to_have_attribute("title", "Done.")
            await expect(quill).to_have_attribute("aria-label", "Quill, Done., unread")
            await expect(quill.locator(".side-bot-meta .side-age")).to_have_count(1)
            await expect(quill.locator(".side-bot-unread")).to_be_visible()
            # Its conversation is a chat of its All chats as every chat is (item 1328: a phone's list is the Mac's): its
            # title in one line, its age and the unread dot at the right; the bot's name is the head's.
            await open_all_chats(page, "Quill")
            await expect(page.locator("#sidebar .side-scope-title")).to_have_text("Quill: all chats")
            await expect(page.locator(".side-runs .spinner")).to_have_count(0)
            row: Locator = page.locator(".side-runs .side-chat").filter(has_text="Draft a short note")
            await expect(row.locator(".side-run-goal")).to_have_text("Draft a short note")
            home = (await client.get(f"/api/agents/{agent_id}")).json()["home"]
            link: Locator = row.locator("a.side-run")
            await expect(link).to_have_attribute("href", f"#/runs/{home['latest_run_id']}")
            # Unread until its chat is open; the row's dot goes then (item 1235). The bot's row opens its conversation.
            await expect(row.locator(".side-unread")).to_be_visible()
            await back_to_bots(page)
            await quill.click()
            await page.wait_for_url(f"**/#/runs/{home['latest_run_id']}")
            await page.get_by_role("button", name="Show sidebar").click()
            await expect(quill.locator(".side-bot-unread")).to_have_count(0)
            await expect(quill).to_have_attribute("aria-current", "page")
            await open_all_chats(page, "Quill")
            await expect(row.locator(".side-unread")).to_have_count(0)
            await expect(link).to_have_attribute("aria-current", "page")
            await context.close()
        finally:
            await browser.close()


async def test_a_phone_opens_an_agent_as_a_chat_and_goes_back_to_the_chats(
    served: tuple[RunManager, httpx.AsyncClient],
) -> None:
    """Item 1272: an agent with no chat yet, opened from its row on a phone, loads as a chat does (Dot's three dots, no
    card), stands its face, name and box in the middle of the room under the bar, and its Back is the list of chats,
    not the agents' page. Opened from the agents' page, Back still returns there."""
    _manager, client = served
    port: int | None = client.base_url.port
    assert port is not None
    made = await client.post("/api/agents", json={**_AGENT, "name": "Ledger"})
    assert made.status_code == 201, made.text
    agent_id: str = made.json()["id"]
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel="chrome", headless=True)
        try:
            # No service worker, so that the test can hold the page's read back.
            context = await browser.new_context(
                viewport={"width": 390, "height": 844},
                has_touch=True,
                is_mobile=True,
                reduced_motion="reduce",
                service_workers="block",
            )
            page: Page = await context.new_page()
            await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
            await page.goto(ui_url("127.0.0.1", port, TOKEN))
            held: asyncio.Event = asyncio.Event()

            async def hold(route: Route) -> None:
                await held.wait()
                await route.continue_()

            await page.route("**/api/schedules", hold)
            button: Locator = page.locator(".stagebar-left button")
            await button.click()
            await _bot_row(page, "Ledger").click()
            await expect(page).to_have_url(re.compile(f"#/agents/{agent_id}$"))
            await expect(page.locator("main .chat-loading")).to_be_visible()
            await expect(page.locator("main .agent-home .card")).to_have_count(0)
            held.set()
            top: Locator = page.locator("main .agent-top")
            await expect(page.get_by_role("textbox", name="Message")).to_be_visible()
            # The row above the face takes half of what the face's height leaves, once the page measured it (a resize
            # observer's, at the next frame): read before, the face stood half its height lower (the nightly run).
            await expect(page.locator("main .agent-home")).to_have_attribute(
                "style", re.compile(r"--home-start-h: [1-9]")
            )
            box = await top.bounding_box()
            bar = await page.locator(".stagebar").bounding_box()
            assert box is not None and bar is not None
            room_middle: float = (bar["y"] + bar["height"] + 844) / 2
            assert abs(box["y"] + box["height"] / 2 - room_middle) < 60, (box, bar)
            await expect(button).to_have_attribute("aria-label", "Show sidebar")
            await button.click()
            await expect(page.locator(".sidebar")).to_be_in_viewport()
            await expect(page).to_have_url(re.compile(f"#/agents/{agent_id}$"))
            await page.unroute("**/api/schedules")
            # From the agents' page, Back returns to it.
            await page.goto(f"http://127.0.0.1:{port}/#/agents")
            await page.locator(f"a.agent-card[data-agent='{agent_id}']").click()
            await expect(page).to_have_url(re.compile(f"#/agents/{agent_id}$"))
            await expect(button).to_have_attribute("aria-label", "Back")
            await button.click()
            await expect(page).to_have_url(re.compile(r"#/settings/agents$"))
            await context.close()
        finally:
            await browser.close()


async def test_a_bots_row_leads_where_the_newest_reading_of_the_agents_says(
    served: tuple[RunManager, httpx.AsyncClient],
) -> None:
    """Item 2471, since item 2701 (the bots menu that read the agents as it opened is the list of bots now, which reads
    them as they change): only the newest reading of the agents draws. A reading that began while an earlier one was on
    its way (a run's end, a change of a bot) left the list with the agents of before: a row with a chat led to its page
    (main's browser run 47000517237), or to an older chat. The row leads to the chat once the newest reading has drawn.
    The reads are held so that the newer one begins between the first one's agents and its teams."""
    manager, client = served
    made = await client.post("/api/agents", json={**_AGENT, "name": "Courier"})
    assert made.status_code == 201, made.text
    agent_id: str = made.json()["id"]
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel="chrome", headless=True)
        try:
            page: Page = await _opened(browser, client, f"/agents/{agent_id}")
            await expect(page.get_by_role("textbox", name="Message")).to_be_visible()
            # While the chat starts and ends, the sidebar's readings of the agents fail: it knows the bot with no chat.
            opening: bool = False
            agents_read: int = 0
            newer_asked: asyncio.Event = asyncio.Event()
            newer_held: asyncio.Event = asyncio.Event()
            teams_held: asyncio.Event = asyncio.Event()

            async def agents(route: Route) -> None:
                nonlocal agents_read
                if not opening:
                    await route.abort()
                    return
                agents_read += 1
                if agents_read > 1:
                    newer_asked.set()
                    await newer_held.wait()
                await route.continue_()

            async def teams(route: Route) -> None:
                if opening:
                    await teams_held.wait()
                await route.continue_()

            await page.route("**/api/agents", agents)
            await page.route("**/api/teams", teams)
            first: str = await _sent_from_page(manager, page, "Carry this over")
            opening = True
            # A reading of the agents (a page that changed a bot says so): its agents answer (the chat is in them), its
            # teams are held.
            async with page.expect_response(re.compile(r"/api/agents$")):
                await page.evaluate("window.dispatchEvent(new CustomEvent('dot:agents-changed'))")
            # A newer reading begins, and its agents are held.
            await page.evaluate("window.dispatchEvent(new CustomEvent('dot:agents-changed'))")
            async with asyncio.timeout(10):
                await newer_asked.wait()
            teams_held.set()
            await page.wait_for_timeout(300)
            newer_held.set()
            await _opens(page, "Courier", f"/runs/{first}")
        finally:
            await browser.close()
