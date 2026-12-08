"""An action card of a run (item 2941), through the real daemon to the browser: the run names an app and an action, the
card shows the app's own icon, name and line with one button, the button runs the Connectors page's own step, and the
card says Connected once the owner has connected the app, as it still does when the chat is opened again. The scripted
model plays the run; the adding of GitHub's server is answered by the test, so nothing reaches the network."""

import asyncio
import json
import time
from pathlib import Path

import httpx
import pytest
from phone_stand_ins import MAC, TOKEN, own_home_of, served
from playwright.async_api import Browser, Locator, Page, Route, async_playwright, expect

from dotagent.core.types import JsonArray, JsonObject
from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.runtime import Runtime
from dotagent.store.models import EventRecord, RunRecord
from dotagent.tools.cards import CARDS_EVENT, SHOW_CARDS_TOOL
from dotagent.tools.meta import FINISH_TOOL

pytestmark = [pytest.mark.browser, pytest.mark.asyncio]
CARDS: JsonArray = [
    {"kind": "action", "action": "connect_connector", "target": "github"},
    {"kind": "action", "action": "choose_scope", "target": "github"},
    {"kind": "action", "action": "open_setting", "target": "schedules"},
]
FINISH: ScriptedTurn = ScriptedTurn(
    text="",
    calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "Connect GitHub, then choose.", "success": True}),),
)


async def _done(runtime: Runtime, run_id: str) -> RunRecord:
    deadline: float = time.monotonic() + 30
    while time.monotonic() < deadline:
        run: RunRecord = await runtime.store.get_run(run_id)
        if run.finished_at is not None:
            return run
        await asyncio.sleep(0.05)
    raise AssertionError(f"run {run_id} did not finish")


def _github_server(state: str) -> JsonObject:
    return {
        "name": "github",
        "origin": "connected",
        "address": "https://api.githubcopilot.com/mcp/",
        "service": "github",
        "state": state,
        "tools": [],
        "error": None,
        "link": None,
        "signs_in": False,
        "mark": None,
        "picks_tools": True,
        "plugin": None,
        "left_out": [],
        "owner_client": False,
    }


class _Github:
    """Where GitHub's server stands in the test: not added, being tried, or ready."""

    def __init__(self) -> None:
        self.state: str = "none"
        self.added: list[str] = []

    async def servers(self, route: Route) -> None:
        if route.request.method == "POST":
            self.added.append(route.request.post_data or "")
            self.state = "trying"
            await route.fulfill(json=_github_server("trying"))
            return
        answer: dict[str, list[JsonObject]] = await (await route.fetch()).json()
        if self.state != "none":
            answer["servers"] = [*answer["servers"], _github_server(self.state)]
            for service in answer["services"]:
                service["added"] = service["added"] or service["id"] == "github"
        await route.fulfill(json=answer)

    async def offered(self, route: Route) -> None:
        await route.fulfill(
            json={"server": "github", "tools": [{"name": "list_repositories", "description": "Lists"}], "allow": []}
        )


async def test_an_action_card_connects_an_app_updates_when_it_is_done_and_keeps_its_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home: Path = own_home_of(tmp_path, monkeypatch)
    async with served(home) as (client, port, runtime):
        provider: str = parse_model_ref(SCRIPTED_MODEL).provider
        show: ScriptedTurn = ScriptedTurn(
            text="", calls=(ScriptedCall(tool=SHOW_CARDS_TOOL, arguments={"cards": CARDS}),)
        )
        await runtime.router.register(provider, ScriptedProvider(provider, [show, FINISH]))
        response: httpx.Response = await client.post(
            "/runs",
            headers=MAC,
            json={"goal": "Connect GitHub", "model": SCRIPTED_MODEL, "approvals": "yolo", "goal_mode": False},
        )
        assert response.status_code == 201, response.text
        run_id: str = str(response.json()["id"])
        assert (await _done(runtime, run_id)).status == "done"
        events: list[EventRecord] = await runtime.store.events_of_kind(run_id, CARDS_EVENT, 10)
        # The event holds the action and the app, nothing the run could aim at an address, and it is kept for replay.
        assert [event.data["cards"] for event in events] == [CARDS]
        github: _Github = _Github()
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
            try:
                page: Page = await browser.new_page(reduced_motion="reduce")
                await page.add_init_script(f'localStorage.setItem("dot.token", {json.dumps(TOKEN)})')
                await page.route("**/api/mcp/servers", github.servers)
                await page.route("**/api/mcp/servers/github/offered", github.offered)
                errors: list[str] = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                address: str = f"http://127.0.0.1:{port}/#/runs/{run_id}"
                connect: Locator = page.locator('.action-card[data-action="connect_connector"]')
                choose: Locator = page.locator('.action-card[data-action="choose_scope"]')
                for width in (1280, 390):
                    await page.set_viewport_size({"width": width, "height": 900})
                    if page.url == address:
                        await page.reload(wait_until="commit")
                    else:
                        await page.goto(address, wait_until="commit")
                    # The app's own icon, name and line, and one button.
                    await expect(connect.get_by_role("heading", name="GitHub")).to_be_visible(timeout=90_000)
                    await expect(connect.locator(".plugin-mark svg")).to_be_visible()
                    await expect(connect.locator("p")).not_to_be_empty()
                    await expect(connect.get_by_role("button")).to_have_count(1)
                    await expect(connect.get_by_role("button", name="Connect")).to_be_visible()
                    assert await page.evaluate(
                        "() => document.documentElement.scrollWidth <= document.documentElement.clientWidth"
                    )
                    # The choose card waits for the same app; a setting's card opens its page.
                    await expect(choose.get_by_role("button", name="Connect")).to_be_visible()
                    schedules: Locator = page.locator('.action-card[data-action="open_setting"]')
                    await expect(schedules.get_by_role("link", name="Open")).to_have_attribute(
                        "href", "#/settings/schedules"
                    )
                # Connect runs the Connectors page's own step: GitHub asks for its key in the page's own dialog, then
                # the server is added and tried, and the card says so while it waits.
                await connect.get_by_role("button", name="Connect").click()
                await page.get_by_label("GitHub: Personal access key").fill("ghp_test")
                # The card says Connecting… as the press is taken, before the request goes: the test waits for it.
                async with page.expect_request(
                    lambda request: request.method == "POST" and request.url.endswith("/api/mcp/servers")
                ):
                    await page.get_by_role("button", name="Add", exact=True).click()
                await expect(connect.get_by_role("button", name="Connecting…")).to_be_disabled()
                assert len(github.added) == 1 and '"service":"github"' in github.added[0].replace(" ", "")
                assert not errors, errors
                # The server answers: the card says Connected, with no button, and the next card offers the next step.
                github.state = "ready"
                await page.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")
                await expect(connect.locator(".badge")).to_have_text("Connected")
                await expect(connect.get_by_role("button")).to_have_count(0)
                await expect(choose.get_by_role("button", name="Choose")).to_be_visible()
                await choose.get_by_role("button", name="Choose").click()
                await expect(page.get_by_role("dialog")).to_contain_text("Choose the actions of github")
                await page.keyboard.press("Escape")
                # The card is a durable item of the chat: opened again, it shows where the app stands now.
                await page.reload(wait_until="commit")
                await expect(connect.locator(".badge")).to_have_text("Connected", timeout=90_000)
                assert not errors, errors
            finally:
                await browser.close()
