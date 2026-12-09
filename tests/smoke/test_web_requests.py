"""Count the API requests of opening the web app and then opening a chat on localhost."""

import asyncio
from collections import Counter
from urllib.parse import urlsplit

import pytest
from dock_scenario import read_login, scene
from playwright.async_api import Browser, Page, Request, async_playwright, expect

from dotagent.server.links import ui_url

pytestmark = [pytest.mark.browser, pytest.mark.asyncio]


async def _quiet(changed: asyncio.Event) -> None:
    """Let debounced reads finish; a new request restarts the quiet window."""
    async with asyncio.timeout(10):
        while True:
            changed.clear()
            try:
                await asyncio.wait_for(changed.wait(), timeout=0.6)
            except TimeoutError:
                return


async def test_opening_the_web_app_and_a_chat_uses_few_api_requests() -> None:
    async with scene(await read_login(), "rest") as resting, async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(headless=True)
        try:
            page: Page = await browser.new_page(service_workers="block")
            await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
            counts: Counter[str] = Counter()
            changed = asyncio.Event()

            def note(request: Request) -> None:
                path = urlsplit(request.url).path
                if path.startswith("/api/"):
                    counts[path] += 1
                    changed.set()

            page.on("request", note)
            await page.goto(ui_url("127.0.0.1", resting.port, resting.token))
            await expect(page.locator(".composer textarea").first).to_be_visible(timeout=15_000)
            await expect(page.locator(f"a.side-run[href='#/runs/{resting.run.id}']")).to_have_count(1)
            # Compare the same two phases even when the stream opens slowly.
            async with asyncio.timeout(12):
                await page.evaluate("""async () => {
                    const state = await import('/js/state.js');
                    if (state.getSnapshot().stream === 'live') return;
                    await new Promise(resolve => {
                      const stop = state.onChange(snapshot => {
                        if (snapshot.stream !== 'live') return;
                        stop();
                        resolve();
                      });
                    });
                }""")
            await _quiet(changed)
            print("shell", sum(counts.values()), sorted(counts.items()))
            # A late first stream still catches up; never read the same list both as a summary and a view.
            assert counts["/api/threads"] == 0, counts
            assert 0 < counts["/api/threads/view"] <= 2, counts
            assert 0 < counts["/api/activity"] <= 3, counts
            # This includes the initial look read and the shared sidebar/composer read.
            assert counts["/api/agents"] == 2, counts
            assert counts["/api/teams"] == 1, counts
            counts.clear()
            await page.evaluate("(id) => { location.hash = '#/runs/' + id; }", resting.run.id)
            await expect(page.get_by_role("article", name="Answer").get_by_text("Done.")).to_be_visible(timeout=15_000)
            await _quiet(changed)
            print("chat", sum(counts.values()), sorted(counts.items()))
            prefix: str = f"/api/threads/{resting.run.thread_id}"
            assert counts[f"{prefix}/view"] == 1, counts
            assert all(counts[f"{prefix}/{name}"] == 0 for name in ("queue", "tasks", "reactions", "branched-from")), (
                counts
            )
            # A different answer on the same origin cannot reuse a proof from the earlier successful reads.
            await page.route("**/api/proof?*", lambda route: route.fulfill(json={"not": "a proof"}))
            status_reads: int = counts["/api/status"]
            refused: object = await page.evaluate(
                "() => import('/js/api.js').then(({ api }) => api.get('/status')).then(() => false, () => true)"
            )
            assert refused is True
            assert counts["/api/status"] == status_reads, counts
        finally:
            await browser.close()
