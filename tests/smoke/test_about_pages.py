"""Settings › System's facts of the daemon in their groups (item 378), Diagnostics (item 370) and Open source licences
(item 371), on a served daemon in Chrome, wide and light, on a phone and dark. Diagnostics lists the daemon's own
process and those it started, the room its files take, and a log's last lines with its secrets masked and a
filter; a name that is not a log is refused. The rows that lead to the two pages end in a chevron that points right, the
processes are counted in the singular for one, and on a phone the table of processes wears a cue that more lies to its
right (item 437). The licences list the notices that come with the pages, the Python packages
beside the daemon with a search, and the tools Dot uses. Nothing outside this Mac is reached: the logs are a folder of
the test's own."""

import asyncio
import os
import re
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date, timedelta
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

import httpx
import pytest
import pytest_asyncio
from playwright.async_api import Browser, FloatRect, Locator, Page, async_playwright, expect

from dotagent.agent.manager import RunManager
from dotagent.config import AppConfig, load_default_config
from dotagent.evals.runner import eval_config, eval_environment, scratch_home
from dotagent.runtime import Runtime, close_runtime, open_runtime
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config
from dotagent.server.links import ui_url
from dotagent.store.daily import DailyMetric, local_day
from dotagent.tools.shell import read_login_env

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

TOKEN: str = "about-pages-token"
# A key of the form the masking knows, which must not reach the page.
_SECRET: str = "sk-ant-api03-abcdefghijklmnopqrstuvwxyz0123456789"
_SHOTS: tuple[tuple[int, Literal["light", "dark"]], ...] = ((1280, "light"), (390, "dark"))


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def login_env() -> dict[str, str]:
    return await read_login_env(load_default_config().shell.login_env_timeout_s, ())


@pytest.fixture
def logs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Dot's log folder for the test, with a log whose second line holds a key."""
    folder: Path = tmp_path / "logs"
    folder.mkdir()
    monkeypatch.setenv("DOT_LOG_DIR", str(folder))
    (folder / "dotx.log").write_text(
        f"first line\nAuthorization: Bearer {_SECRET}\nthe daemon started\n", encoding="utf-8"
    )
    return folder


@asynccontextmanager
async def _daemon(login_env: dict[str, str]) -> AsyncIterator[tuple[Runtime, str]]:
    """A daemon in the home of the environment, served at the address it yields."""
    config: AppConfig = eval_config(load_default_config())
    # Developer mode on (item 3020): Diagnostics is listed only then.
    developer: AppConfig = config.model_copy(
        update={"assistant": config.assistant.model_copy(update={"developer_mode": True})}
    )
    runtime: Runtime = await open_runtime(developer, login_env)
    try:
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
            yield runtime, f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            stopping.set()
            await serving
            await manager.shutdown()
    finally:
        await close_runtime(runtime)


def _fold(page: Page, title: str) -> Locator:
    """The folding card of the System page whose title is ``title`` (item 411)."""
    return page.locator("section.card.fold", has=page.locator(".fold-title", has_text=title))


async def _settled_boxes(card: Locator) -> tuple[FloatRect | None, FloatRect | None]:
    """The boxes of a fold's title and of its summary once they stand still: two looks two frames apart agree.
    Measured as the fold was drawn again, the summary stood a line under the title on a slow runner."""
    deadline: float = time.monotonic() + 5.0
    before: tuple[FloatRect | None, FloatRect | None] | None = None
    while True:
        await card.evaluate("() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))")
        now = (await card.locator(".fold-title").bounding_box(), await card.locator(".fold-summary").bounding_box())
        if now == before or time.monotonic() > deadline:
            return now
        before = now


async def test_diagnostics_and_the_licences_show_what_is_there(
    login_env: dict[str, str], logs: Path, tmp_path: Path
) -> None:
    with scratch_home() as home, eval_environment(home, {}):
        async with _daemon(login_env) as (runtime, address), async_playwright() as playwright:
            async with httpx.AsyncClient(base_url=address, headers={"Authorization": f"Bearer {TOKEN}"}) as client:
                processes = (await client.get("/api/diagnostics/processes")).json()
                assert processes["daemon_pid"] == os.getpid() == processes["processes"][0]["pid"]
                assert processes["processes"][0]["depth"] == 0
                tail = (await client.get("/api/diagnostics/logs/dotx.log", params={"lines": 10})).json()
                assert tail["lines"][0] == "first line" and tail["lines"][-1] == "the daemon started"
                assert _SECRET not in "\n".join(tail["lines"])
                refused = await client.get("/api/diagnostics/logs/..%2Fdotx.log", params={"lines": 10})
                # The guard refuses a path with a dot segment before any route sees it (item 419).
                assert refused.status_code == 400 and "segment is refused" in refused.text, refused.text
                assert (await client.get("/api/diagnostics/logs/dotx.log", params={"lines": 0})).status_code == 422
                disk = (await client.get("/api/diagnostics/disk")).json()
                assert [folder["name"] for folder in disk["folders"]][-1] == "Dot's home in all"
                licences = (await client.get("/api/licences")).json()
                assert any(item["name"].lower() == "fastapi" and item["licence"] for item in licences["packages"])
                # The languages' logos carry Simple Icons' notice (item 547).
                assert {"Inter", "GeistMono", "Lucide", "js/appearance", "js/character", "icons/languages"} <= {
                    notice["name"] for notice in licences["bundled"]
                }
                assert [tool["name"] for tool in licences["tools"]] == [
                    "Google Chrome",
                    "Ollama",
                    "Node.js",
                    "Tailscale",
                    "OpenCode",
                ]
            host, port = "127.0.0.1", int(address.rpartition(":")[2])
            browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
            try:
                for width, scheme in _SHOTS:
                    page: Page = await browser.new_page(
                        viewport={"width": width, "height": 900}, color_scheme=scheme, reduced_motion="reduce"
                    )
                    await page.goto(ui_url(host, port, TOKEN))
                    await page.goto(f"{address}/#/settings/system")
                    # Dot's facts stand under Details, shut until it is opened (item 625), in four groups, each a
                    # heading over its rows of a label and a value.
                    await expect(_fold(page, "Details")).to_have_attribute("data-open", "false")
                    await _fold(page, "Details").locator(".fold-toggle").click()
                    await expect(_fold(page, "Details")).to_have_attribute("data-open", "true")
                    groups = page.locator(".kv-group")
                    await expect(groups.get_by_role("heading")).to_have_text(
                        ["This Dot", "How it acts", "What it works with", "Models"]
                    )
                    await expect(groups.first.locator("dt")).to_have_text(
                        ["Version", "Process id", "Uptime", "Started", "Address", "Home"]
                    )

                    # Each section folds and stays as it was left, in this browser (item 411); the Permissions card says
                    # in its summary what is missing, and no part of it says "null", as an empty note did.
                    await expect(_fold(page, "Permissions").locator(".fold-summary .badge")).to_have_text(
                        re.compile(r"^(all granted|missing: .+)$")
                    )
                    await expect(_fold(page, "Permissions").locator(".fold-body")).not_to_contain_text("null")
                    for title in ("Details", "Permissions", "About this Dot", "Health checks"):
                        await expect(_fold(page, title)).to_have_count(1)
                    # The emergency stop is a card (item 564) and the health checks fold as the cards under them do,
                    # their head saying how they stand (item 576), with three tiles over them that say how the daemon,
                    # the permissions and the checks stand.
                    await expect(page.get_by_role("region", name="Emergency stop")).to_contain_text("Stop everything")
                    await expect(_fold(page, "Health checks").locator(".fold-summary")).to_have_text(
                        re.compile(r"^\d+ of \d+ ok$")
                    )
                    # A card that folds keeps its head on its ground, on a phone and wide (item 576): folded, it is a
                    # row with the card's ground, not a bare line of the page.
                    for title in ("Details", "Permissions", "About this Dot", "Health checks"):
                        card = _fold(page, title)
                        ground: str = await card.evaluate("(card) => getComputedStyle(card).backgroundColor")
                        assert ground not in ("rgba(0, 0, 0, 0)", "transparent"), (title, ground)
                        card_box = await card.bounding_box()
                        head_box = await card.locator(".card-head").bounding_box()
                        assert card_box is not None and head_box is not None, title
                        assert head_box["y"] >= card_box["y"] and head_box["x"] >= card_box["x"], (title, card_box)
                    await expect(page.get_by_role("group", name="Dot", exact=True)).to_contain_text("Running")
                    await expect(page.get_by_role("group", name="Health")).to_contain_text(re.compile(r"\d+ of \d+ ok"))
                    await _fold(page, "Details").locator(".fold-toggle").click()
                    await expect(_fold(page, "Details")).to_have_attribute("data-open", "false")
                    await page.reload()
                    await expect(_fold(page, "Details")).to_have_attribute("data-open", "false")
                    await _fold(page, "Details").locator(".fold-toggle").click()
                    await expect(_fold(page, "Details")).to_have_attribute("data-open", "true")
                    # On a phone a folded card reads as one row: its title and its facts stay on the same line, beside
                    # the actions, rather than the facts dropping onto a second line under the title (item 549).
                    if width < 960:
                        for title in ("Details", "Permissions"):
                            card = _fold(page, title)
                            title_box, summary_box = await _settled_boxes(card)
                            assert title_box is not None and summary_box is not None, title
                            title_middle = title_box["y"] + title_box["height"] / 2
                            summary_middle = summary_box["y"] + summary_box["height"] / 2
                            assert abs(title_middle - summary_middle) <= 4, (title, title_box, summary_box)
                            assert summary_box["x"] >= title_box["x"] + title_box["width"], (
                                title,
                                title_box,
                                summary_box,
                            )
                    await page.screenshot(path=tmp_path / f"system-{width}-{scheme}.png", full_page=True)
                    # The rows that open the two pages end in a chevron that points right, as drawn: turned a quarter
                    # round it pointed up, as a fold does.
                    rows: Locator = page.locator(".about-row")
                    await expect(rows).to_have_count(2)
                    for row in await rows.all():
                        assert await row.locator(".icon").evaluate("(mark) => getComputedStyle(mark).rotate") == "none"
                    await expect(rows.first).to_contain_text("how much space its files take, and what its logs say")
                    await page.locator(".about-row", has_text="Diagnostics").click()
                    await expect(page).to_have_url(f"{address}/#/settings/diagnostics")
                    await expect(page.locator(".set-lead")).to_have_text(
                        "Find out what went wrong by checking Dot's programs, their use of this Mac's resources, "
                        "how much space Dot's files take, and its logs. All of this is read on this Mac."
                    )
                    # The processes are counted in the singular for one; the table scrolls sideways in its box on a
                    # phone, whose edge fades while more lies to the right.
                    await expect(page.locator(".card-head .small.muted").first).to_have_text(
                        re.compile(r"^\d+ process")
                    )
                    totals: str = await page.locator(".card-head .small.muted").first.inner_text()
                    counted = re.match(r"(\d+) (process|processes) · ", totals)
                    assert counted is not None, totals
                    assert (counted.group(2) == "process") == (counted.group(1) == "1"), totals
                    await expect(page.locator(".table-scroll").first).to_have_attribute(
                        "data-scroll", "more" if width < 720 else "end"
                    )
                    await expect(page.locator("tr[data-pid]").first).to_contain_text("(Dot itself)")
                    await expect(page.locator(".folder-row .row-title", has_text="Dot's home in all")).to_be_visible()
                    lines = page.locator(".log-lines")
                    await expect(lines).to_contain_text("the daemon started")
                    await expect(lines).not_to_contain_text(_SECRET)
                    await page.get_by_role("searchbox", name="Filter the lines").fill("first")
                    await expect(lines).to_have_text("first line")
                    await page.screenshot(path=tmp_path / f"diagnostics-{width}-{scheme}.png", full_page=True)
                    await page.goto(f"{address}/#/settings/system")
                    await page.locator(".about-row", has_text="Open source licences").click()
                    await expect(page).to_have_url(f"{address}/#/settings/licences")
                    await expect(page.locator(".notice-name", has_text="Inter")).to_be_visible()
                    await page.get_by_role("searchbox", name="Find a package").fill("fastapi")
                    await expect(page.locator("tr[data-package]:visible").first).to_contain_text("fastapi")
                    await expect(page.locator(".tool-row")).to_have_count(5)
                    await page.screenshot(path=tmp_path / f"licences-{width}-{scheme}.png", full_page=True)
                    await page.close()
                # Checks that cannot be read say so in their tiles too, not "Checking" or "Reading" for ever (item 564).
                failing: Page = await browser.new_page(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
                await failing.goto(ui_url(host, port, TOKEN))
                for refused_path in ("**/api/doctor", "**/api/desktop/permissions"):
                    await failing.route(
                        refused_path, lambda route: route.fulfill(status=500, json={"detail": "refused by the test"})
                    )
                await failing.goto(f"{address}/#/settings/system")
                await expect(failing.get_by_role("group", name="Health")).to_contain_text("Could not run")
                await expect(failing.get_by_role("group", name="Permissions")).to_contain_text("Could not read")
                # Their fold says so at its head too, where a folded card would show a count of an earlier run.
                await expect(_fold(failing, "Health checks").locator(".fold-summary")).to_have_text("could not run")
                await failing.close()
                # A finding that says much shows its first two lines and a button for the rest (item 576): the skills
                # check of the owner's Mac named every skill, more than a hundred, and filled the page.
                long: str = "132 skill(s) (" + ", ".join(f"skill-{index}-of-the-plugins" for index in range(132)) + ")"

                async def with_long_skills(route) -> None:
                    answer = await route.fetch()
                    checks = [check for check in await answer.json() if check["name"] != "skills"]
                    checks.insert(0, {"name": "skills", "ok": False, "required": False, "detail": long})
                    await route.fulfill(response=answer, json=checks)

                wordy: Page = await browser.new_page(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
                await wordy.goto(ui_url(host, port, TOKEN))
                await wordy.route("**/api/doctor", with_long_skills)
                await wordy.goto(f"{address}/#/settings/system")
                # The checks stand in a fold that is shut until it is opened (item 625); the tiles say how they stand.
                await _fold(wordy, "Health checks").locator(":scope > .card-head > .fold-toggle").click()
                await expect(_fold(wordy, "Health checks")).to_have_attribute("data-open", "true")
                skills: Locator = wordy.locator('.health-row[data-check="skills"]')
                detail: Locator = skills.locator(".health-detail")
                await expect(detail).to_have_class(re.compile(r"\bclipped\b"))
                clipped = await detail.bounding_box()
                more: Locator = skills.get_by_role("button", name="Show all")
                await more.click()
                await expect(skills.get_by_role("button", name="Show less")).to_have_attribute("aria-expanded", "true")
                opened = await detail.bounding_box()
                assert clipped is not None and opened is not None
                assert clipped["height"] < 60 < opened["height"], (clipped, opened)
                # Folded, the checks are one row whose head says how they stand, and stay folded after a reload.
                await _fold(wordy, "Health checks").locator(":scope > .card-head > .fold-toggle").click()
                await expect(_fold(wordy, "Health checks")).to_have_attribute("data-open", "false")
                await expect(skills).to_be_hidden()
                await wordy.reload()
                await expect(_fold(wordy, "Health checks")).to_have_attribute("data-open", "false")
                # Run again that fails says so at the head of the folded checks, not the count of the run before.
                summary: Locator = _fold(wordy, "Health checks").locator(".fold-summary")
                await expect(summary).to_have_text(re.compile(r"^\d+ of \d+ ok$"))
                await wordy.unroute("**/api/doctor")
                await wordy.route(
                    "**/api/doctor", lambda route: route.fulfill(status=500, json={"detail": "refused by the test"})
                )
                await wordy.get_by_role("button", name="Run again").click()
                await expect(summary).to_have_text("could not run")
                await wordy.close()
            finally:
                await browser.close()


async def test_the_speed_page_shows_each_stage_of_the_runs_with_its_percentiles(login_env: dict[str, str]) -> None:
    """Settings › Maintenance › Speed (item 2003): a run's recorded events read as the table `dotx perf` prints,
    one card a stage, wide and light and on a phone in the dark, the slow counts in the bad colour; the 7 days read the
    same run, and a window the API does not know is refused."""
    with scratch_home() as home, eval_environment(home, {}):
        async with _daemon(login_env) as (runtime, address), async_playwright() as playwright:
            # The events of one run, as the loop records them: its start, its reads, two steps and a tool between.
            await runtime.store.add_event("run_speed", "run_started", {"model": "m:x"})
            await runtime.store.add_event("run_speed", "start_reads", {"seconds": {"notes": 0.4, "skills": 0.2}})
            await runtime.store.add_event(
                "run_speed",
                "model_call",
                {"purpose": "step", "model": "m:x", "seconds": 0.0, "first_token_seconds": None},
            )
            await runtime.store.add_event("run_speed", "tool_result", {"tool": "shell", "seconds": 4.5, "ran_s": 4.5})
            await runtime.store.add_event(
                "run_speed",
                "model_call",
                {"purpose": "step", "model": "m:x", "seconds": 0.0, "first_token_seconds": None},
            )
            async with httpx.AsyncClient(base_url=address, headers={"Authorization": f"Bearer {TOKEN}"}) as client:
                week = (await client.get("/api/diagnostics/speed", params={"window": "7d"})).json()
                assert week["runs"] == 1 and week["window"] == "7d"
                assert {(row["stage"], row["name"]) for row in week["rows"]} >= {
                    ("start", "start → first model call"),
                    ("start_read", "notes"),
                    ("gap", "between steps"),
                    ("tool", "shell"),
                }
                assert (await client.get("/api/diagnostics/speed", params={"window": "1y"})).status_code == 422
            host, port = "127.0.0.1", int(address.rpartition(":")[2])
            browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
            try:
                for width, scheme in _SHOTS:
                    page: Page = await browser.new_page(
                        viewport={"width": width, "height": 900}, color_scheme=scheme, reduced_motion="reduce"
                    )
                    await page.goto(ui_url(host, port, TOKEN))
                    await page.goto(f"{address}/#/settings/speed")
                    cards: Locator = page.locator("section.card")
                    await expect(cards.locator(".card-head")).to_have_text(
                        [
                            "From starting the task to asking the AI for the first time",
                            "What Dot reads at the start of a task",
                            "Between two steps",
                            "Between two steps, Dot's own time (less the model calls in between)",
                            "Model calls, by model and purpose",
                            "Tool calls, their running time",
                        ]
                    )
                    shell: Locator = cards.last.locator("tr", has=page.locator("td", has_text="shell"))
                    await expect(shell.locator("td")).to_have_text(["shell", "1", "4.5", "4.5", "4.5", "4.5", "1"])
                    bad: str = await shell.locator("td.speed-slow").evaluate("(cell) => getComputedStyle(cell).color")
                    ink: str = await shell.locator("td").first.evaluate("(cell) => getComputedStyle(cell).color")
                    assert bad != ink
                    await page.get_by_role("button", name="Last 7 days").click()
                    await expect(page.locator("p.small.muted")).to_have_text(
                        "1 task started in the last 7 days. Times are in seconds."
                    )
                    # Nothing on the page is wider than the window: a table scrolls in its own box.
                    wide: bool = await page.evaluate(
                        "() => document.documentElement.scrollWidth > document.documentElement.clientWidth"
                    )
                    assert not wide, width
                    await page.close()
            finally:
                await browser.close()


async def test_the_speed_page_shows_each_days_numbers_with_today_and_the_change(login_env: dict[str, str]) -> None:
    """Item 2305: Day by day reads the numbers the daemon kept (item 2304) and today's as its events say so far: a line
    a number in four groups, today's value, its change since yesterday in words and in the good or bad colour, and a bar
    a day, wide and light and on a phone in the dark; the API refuses more days than it keeps."""
    with scratch_home() as home, eval_environment(home, {}):
        async with _daemon(login_env) as (runtime, address), async_playwright() as playwright:
            zone: ZoneInfo = runtime.schedule_zone
            today: date = local_day(time.time(), zone)
            yesterday: str = (today - timedelta(days=1)).isoformat()
            await runtime.store.put_day_metrics(
                yesterday,
                [
                    DailyMetric(day=yesterday, name="runs", dim="", value=6, n=6),
                    DailyMetric(day=yesterday, name="ending", dim="stopped", value=3, n=3),
                    DailyMetric(day=yesterday, name="first_token_p50", dim="", value=2.4, n=40),
                    DailyMetric(day=yesterday, name="achieved_share", dim="", value=0.5, n=10),
                ],
            )
            async with httpx.AsyncClient(base_url=address, headers={"Authorization": f"Bearer {TOKEN}"}) as client:
                view = (await client.get("/api/diagnostics/daily", params={"days": 14})).json()
                assert len(view["days"]) == 14 and view["days"][-1] == view["today"] == today.isoformat()
                assert {"day": yesterday, "name": "ending", "dim": "stopped", "value": 3.0, "n": 3} in view["rows"]
                assert {(row["day"], row["name"]) for row in view["rows"]} >= {(today.isoformat(), "runs")}
                assert (await client.get("/api/diagnostics/daily", params={"days": 61})).status_code == 422
            host, port = "127.0.0.1", int(address.rpartition(":")[2])
            browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
            try:
                for width, scheme in _SHOTS:
                    page: Page = await browser.new_page(
                        viewport={"width": width, "height": 900}, color_scheme=scheme, reduced_motion="reduce"
                    )
                    await page.goto(ui_url(host, port, TOKEN))
                    await page.goto(f"{address}/#/settings/speed")
                    await page.get_by_role("button", name="Day by day").click()
                    groups: Locator = page.locator("section.daily-group")
                    await expect(groups.locator(".card-head")).to_have_text(
                        ["Faster", "Smarter", "Smoother", "Cheaper"]
                    )
                    stopped: Locator = page.locator('.daily-line[data-line="stopped"]')
                    await expect(stopped.locator(".daily-label")).to_have_text("Tasks you stopped")
                    await expect(stopped.locator(".daily-value")).to_have_text("0")
                    change: Locator = stopped.locator(".daily-change")
                    await expect(change).to_have_text("3 less than yesterday")
                    await expect(change).to_have_class(re.compile(r"\bgood\b"))
                    await expect(stopped.locator("rect.daily-bar")).to_have_count(14)
                    # No step today: today's first token is not there, and yesterday's is not set against nothing.
                    token: Locator = page.locator('.daily-line[data-line="firstToken"]')
                    await expect(token.locator(".daily-value")).to_have_text("–")
                    await expect(token.locator(".daily-change")).to_have_text("Nothing yet today")
                    wide: bool = await page.evaluate(
                        "() => document.documentElement.scrollWidth > document.documentElement.clientWidth"
                    )
                    assert not wide, width
                    await page.close()
            finally:
                await browser.close()
