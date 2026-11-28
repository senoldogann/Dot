"""Several steps of one run waiting in the asks panel (the owner's look of 2026-11-28), on a real server in a browser,
wide and phone-sized: a step on X's page is asked under X's mark as "Allow Dot to post on X?", the panel pages through
every step (each one's own words and what it acts on), and the arrow beside Allow offers Allow once, Always allow in
this chat and Allow all, which approves exactly the steps of the run that may hold, each one by its own decision, and
leaves a payment of the same run waiting. A link the agent wrote to an account's page on X shows X's mark and the
handle; a name in the words with no address stays words. The cost of drawing a panel of seven cards is measured.

No model is called and nothing outside this Mac is reached: the steps are asked of the daemon's own approval broker.
"""

import asyncio
import statistics
import time
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from playwright.async_api import Browser, Locator, Page, async_playwright, expect

from dotagent.agent.approvals import ApprovalOutcome
from dotagent.agent.manager import RunManager
from dotagent.config import load_config
from dotagent.core.paths import ensure_layout
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config
from dotagent.server.links import ui_url
from dotagent.store.models import ApprovalRecord, RunRecord

pytestmark = [pytest.mark.asyncio, pytest.mark.browser]

TOKEN: str = "grouped-approvals-token"
_WAIT_S: float = 30.0
_POSTS: int = 7
# The two sizes every screen is checked at (the owner's lockstep rule of 2026-11-27).
_SIZES: tuple[tuple[int, int], ...] = ((1440, 900), (390, 844))

# Draws a panel of seven X cards `rounds` times and gives the milliseconds of each draw, layout included.
_RENDER_COST: str = """async (rounds) => {
  const { approvalCard, fromEvent } = await import("/js/approvals.js");
  const { createAsksDock } = await import("/js/asksdock.js");
  const args = { tool: "browser_act", kind: "browser_click", risk: "high", summary: "click 'Post'",
    target: "https://x.com/compose/post", amount: null, flags: ["public_post"] };
  const times = [];
  for (let round = 0; round < rounds; round += 1) {
    const start = performance.now();
    const dock = createAsksDock();
    document.body.append(dock.element);
    for (let at = 0; at < 7; at += 1) {
      const data = { approval_id: `apr_cost_${round}_${at}`, tool: "browser_act", summary: `click 'Post' (${at})`,
        severity: "high", args };
      dock.add(approvalCard({ approval: fromEvent("run_cost", data), heading: null, onSettled: () => undefined,
        leftNote: "", onUseHere: null, actor: "Dot" }).node);
    }
    dock.element.getBoundingClientRect();
    times.push(performance.now() - start);
    dock.element.remove();
  }
  return times;
}"""

# The words of an answer with a link to an account on X, a link to a post on X, and a name with no address.
_CHIPS: str = """async () => {
  const { prose } = await import("/js/prose.js");
  const node = prose("Reply to [Brandon Coates](https://x.com/brandoncoates), https://x.com/rashem48 and " +
    "https://x.com/rashem48/status/2126075817050718234; @LadyAshBorg has no link.");
  document.body.append(node);
  const chips = [...node.querySelectorAll("a.service-link")];
  return {
    chips: chips.map((chip) =>
      [chip.dataset.service, chip.textContent, chip.querySelector(".service-link-mark") !== null]),
    links: node.querySelectorAll("a").length,
  };
}"""


@pytest_asyncio.fixture
async def served(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[tuple[Runtime, str]]:
    home: Path = tmp_path / "home"
    monkeypatch.setenv("DOT_HOME", str(home))
    monkeypatch.setenv("DOT_LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("DOT_CHROME_DIR", str(tmp_path / "chrome"))
    ensure_layout()
    (home / "config.toml").write_text(
        '[browser]\nheadless = true\n\n[agent]\ngoal_mode = false\nlessons = "off"\nplaybooks = false\n\n'
        "[memory]\nembed_enabled = false\n",
        encoding="utf-8",
    )
    runtime: Runtime = await build_runtime(load_config(home / "config.toml"))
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
        await close_runtime(runtime)


async def _waiting(runtime: Runtime, run: RunRecord, count: int) -> list[ApprovalRecord]:
    """The pending approvals of ``run`` once there are ``count`` of them, oldest first."""
    async with asyncio.timeout(_WAIT_S):
        while True:
            found: list[ApprovalRecord] = [
                record for record in await runtime.store.list_approvals("pending", 50) if record.run_id == run.id
            ]
            if len(found) == count:
                return sorted(found, key=lambda record: (record.created_at, record.id))
            await asyncio.sleep(0.05)


async def _check_size(runtime: Runtime, address: str, browser: Browser, size: tuple[int, int], shots: Path) -> None:
    width, height = size
    run: RunRecord = await runtime.store.create_run(
        (await runtime.store.create_thread("Evening posts", "ui")).id,
        "Draft tonight's posts and replies on X",
        "task",
        "ollama:none",
        None,
        "ui",
        "medium",
        "standard",
        None,
        "ask",
        False,
        None,
        None,
        None,
    )
    post: dict[str, object] = {
        "tool": "browser_act",
        "kind": "browser_click",
        "risk": "high",
        "target": "https://x.com/compose/post",
        "amount": None,
        "flags": ["public_post"],
    }
    asked: list[asyncio.Task[ApprovalOutcome]] = []
    for number in range(_POSTS):
        args: dict[str, object] = {**post, "summary": f"click 'Post' ({number + 1})"}
        asked.append(
            asyncio.create_task(
                runtime.approvals.request(run.id, "browser_act", f"click 'Post' ({number + 1})", "high", args)
            )
        )
        await _waiting(runtime, run, number + 1)
    # A payment of the same run: never answered with the others.
    payment: dict[str, object] = {**post, "target": "https://x.com/i/premium", "flags": ["financial"]}
    asked.append(asyncio.create_task(runtime.approvals.request(run.id, "browser_act", "click 'Pay'", "high", payment)))
    waiting: list[ApprovalRecord] = await _waiting(runtime, run, _POSTS + 1)
    try:
        page: Page = await browser.new_page(viewport={"width": width, "height": height}, reduced_motion="reduce")
        await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
        await page.goto(ui_url("127.0.0.1", int(address.rpartition(":")[2]), TOKEN))
        await page.goto(f"{address}/#/runs/{run.id}")
        panel: Locator = page.get_by_label("Dot asked you")
        await expect(panel.locator(".approval")).to_have_count(_POSTS + 1, timeout=20_000)
        await expect(panel.locator(".asks-count")).to_have_text(f"1 / {_POSTS + 1}")
        card: Locator = panel.locator(".approval:visible")
        await expect(card.locator(".approval-service")).to_contain_text("X")
        await expect(card.locator(".approval-service-mark svg")).to_have_count(1)
        await expect(card.locator(".approval-question")).to_have_text("Allow Dot to post on X?")
        await expect(card.get_by_role("button", name="Not now")).to_be_visible()
        # Each step is read before any is allowed: the panel pages through them, each with its own words.
        for number in range(2, _POSTS + 1):
            await panel.get_by_role("button", name="Next ask").click()
            await expect(panel.locator(".asks-count")).to_have_text(f"{number} / {_POSTS + 1}")
            await expect(card.locator(".approval-text")).to_contain_text(f"click 'Post' ({number})")
        await page.screenshot(path=str(shots / f"grouped-{width}.png"))
        for _ in range(_POSTS - 1):
            await panel.get_by_role("button", name="Previous ask").click()
        await expect(panel.locator(".asks-count")).to_have_text(f"1 / {_POSTS + 1}")
        await card.get_by_role("button", name="More ways to allow").click()
        menu: Locator = page.get_by_role("menu", name="More ways to allow")
        await expect(menu.get_by_role("menuitem")).to_have_count(3)
        await expect(menu.get_by_role("menuitem", name="Allow once")).to_contain_text("Asks again next time")
        await expect(menu.get_by_role("menuitem", name="Always allow in this chat")).to_be_visible()
        all_of: Locator = menu.get_by_role("menuitem", name="Allow all")
        await expect(all_of).to_contain_text(f"Approve {_POSTS} actions")
        # The shot once the menu (a sheet on a phone) has faded in.
        await page.wait_for_timeout(400)
        await page.screenshot(path=str(shots / f"grouped-menu-{width}.png"))
        await all_of.click()
        async with asyncio.timeout(_WAIT_S):
            outcomes: list[ApprovalOutcome] = list(await asyncio.gather(*asked[:_POSTS]))
        # Exactly the seven posts, each its own decision of the owner's, recorded as such; the payment still waits.
        assert [outcome.status for outcome in outcomes] == ["approved"] * _POSTS
        assert len({outcome.approval_id for outcome in outcomes}) == _POSTS
        for record in waiting[:_POSTS]:
            stored: ApprovalRecord = await runtime.store.get_approval(record.id)
            assert stored.status == "approved" and stored.decided_by == "ui", stored
        assert (await runtime.store.get_approval(waiting[_POSTS].id)).status == "pending"
        await expect(panel.locator(".approval")).to_have_count(1)
        await expect(panel.locator(".approval:visible").get_by_role("button", name="More ways to allow")).to_have_count(
            0
        )
        await panel.locator(".approval:visible").get_by_role("button", name="Not now").click()
        async with asyncio.timeout(_WAIT_S):
            assert (await asked[_POSTS]).status == "denied"
        chips: dict[str, object] = await page.evaluate(_CHIPS)
        assert chips == {"chips": [["x", "Brandon Coates", True], ["x", "rashem48", True]], "links": 3}, chips
        if width == _SIZES[0][0]:
            times: list[float] = await page.evaluate(_RENDER_COST, 20)
            print(f"seven-card panel drawn in {statistics.median(times):.1f} ms (median of 20, max {max(times):.1f})")
        await page.close()
    finally:
        for task in asked:
            task.cancel()
        await asyncio.gather(*asked, return_exceptions=True)


async def test_a_runs_waiting_steps_page_in_one_panel_and_allow_all_answers_each_that_may_hold(
    served: tuple[Runtime, str], tmp_path: Path
) -> None:
    runtime, address = served
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            for size in _SIZES:
                await _check_size(runtime, address, browser, size, tmp_path)
        finally:
            await browser.close()
