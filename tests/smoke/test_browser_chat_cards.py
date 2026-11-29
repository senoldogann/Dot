"""Conversation cards travel through the real daemon to desktop and phone browsers."""

import asyncio
import json
import re
import time
from pathlib import Path

import httpx
import pytest
from phone_stand_ins import MAC, TOKEN, own_home_of, served
from PIL import Image
from playwright.async_api import Browser, Locator, Page, async_playwright, expect

from dotagent.core.types import JsonArray
from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.runtime import Runtime
from dotagent.store.models import EventRecord, RunRecord
from dotagent.tools.cards import CARDS_EVENT, SHOW_CARDS_TOOL
from dotagent.tools.meta import FINISH_TOOL

pytestmark = [pytest.mark.browser, pytest.mark.asyncio]
TITLE: str = "Visits by month"
UNTRUSTED_TEXT: str = '<img src="/missing" onerror="window.cardCodeRan = true">\nLiteral post text'
CHOICE: str = "Show the monthly totals"
POST_URL: str = "https://x.com/example/status/123456"
POSTED_TEXT: str = "A published post, set as X sets it."
REPLIED_TEXT: str = "A written decision beats raw notes."
CARDS: JsonArray = [
    {
        "kind": "chart",
        "title": TITLE,
        "chart_type": "bar",
        "x": ["Jan", "Feb", "Mar"],
        "series": [{"name": "Visits", "values": [4, 7, 9]}],
        "unit": "visits",
    },
    {"kind": "post", "platform": "x", "state": "draft", "text": UNTRUSTED_TEXT},
    {"kind": "post", "platform": "x", "state": "draft", "text": "Second draft", "author": {"handle": "@example"}},
    {
        "kind": "post",
        "platform": "x",
        "state": "draft",
        "text": "@diego Agreed.",
        "author": {"handle": "example"},
        "in_reply_to": {
            "author": {"name": "Diego Ramos", "handle": "diego", "verified": True},
            "text": REPLIED_TEXT,
            "url": "https://x.com/diego/status/1",
        },
        "note": "Answers his point first",
    },
    {"kind": "choice", "prompt": "Which report?", "options": [CHOICE, "Show the yearly total"]},
    {"kind": "image_gallery", "title": "Reference", "images": [{"path": "chart-preview.png", "alt": "Blue sample"}]},
]
FINISH: ScriptedTurn = ScriptedTurn(
    text="",
    calls=(
        ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "Here are the drafts and the chart.", "success": True}),
    ),
)


async def _done(runtime: Runtime, run_id: str) -> RunRecord:
    deadline: float = time.monotonic() + 30
    while time.monotonic() < deadline:
        run: RunRecord = await runtime.store.get_run(run_id)
        if run.finished_at is not None:
            return run
        await asyncio.sleep(0.05)
    raise AssertionError(f"run {run_id} did not finish")


async def _check_cards(page: Page, width: int, shots: Path) -> None:
    chart: Locator = page.get_by_role("img", name=f"{TITLE}, bar chart")
    await expect(chart).to_be_visible(timeout=90_000)
    await expect(chart.locator("rect")).to_have_count(3)
    await page.get_by_text("Chart data", exact=True).click()
    await expect(page.get_by_role("cell", name="9", exact=True)).to_be_visible()
    carousel: Locator = page.get_by_role("group", name="Posts")
    await expect(carousel.locator("article")).to_have_count(3)
    assert await carousel.evaluate("(node) => node.scrollWidth > node.clientWidth")
    assert await page.evaluate("() => document.documentElement.scrollWidth === window.innerWidth")
    first: Locator = carousel.locator("article").first
    assert await first.locator(".post-text").text_content() == UNTRUSTED_TEXT
    await expect(first.locator("img")).to_have_count(0)
    assert not await page.evaluate("() => window.cardCodeRan === true")
    # The owner's own draft: "Draft" for a name, no handle when Settings holds none, a copy button and one action.
    await expect(first.locator(".post-name")).to_have_text("Draft")
    await expect(first.locator(".post-handle")).to_have_text("")
    await expect(first.get_by_role("button", name="Copy the post")).to_be_visible()
    await expect(first.get_by_role("link", name="Open on X")).to_have_count(0)
    shared: Locator = carousel.get_by_role("article", name="Post on X by @example")
    await expect(shared.locator(".post-name")).to_have_text("Posted")
    await expect(shared.locator(".post-handle")).to_have_text("@example")
    link: Locator = shared.get_by_role("link", name="Open on X")
    await expect(link).to_have_attribute("href", POST_URL)
    await expect(shared.locator(".post-text")).to_have_text(POSTED_TEXT)
    await expect(shared.get_by_role("button", name="Use this draft")).to_have_count(0)
    # A reply draws the post it answers above it, joined by the thread line, its author's verified mark beside the name.
    reply: Locator = carousel.get_by_role("article", name="X reply draft to @diego")
    await expect(reply.locator(".post-replied .post-name")).to_have_text("Diego Ramos")
    await expect(reply.get_by_role("img", name="Verified")).to_be_visible()
    await expect(reply.locator(".post-replied-text")).to_have_text(REPLIED_TEXT)
    await expect(reply.locator(".post-line")).to_be_visible()
    assert (await reply.locator(".post-line").bounding_box() or {"height": 0})["height"] > 8
    await expect(reply.locator(".post-note")).to_have_text("Answers his point first")
    # The reply was cancelled: its own name line says so, the answered author's name stays, and no button is left.
    await expect(reply).to_have_class(re.compile(r"\bpost-cancelled\b"))
    await expect(reply.locator(".post-answer .post-name")).to_have_text("Cancelled")
    await expect(reply.get_by_role("button")).to_have_count(0)
    # The cards of a row are as tall as each other, so their actions line up.
    heights: list[float] = [
        (await card.bounding_box() or {"height": 0})["height"] for card in await carousel.locator("article").all()
    ]
    assert max(heights) - min(heights) < 1, heights
    await carousel.scroll_into_view_if_needed()
    await carousel.screenshot(path=shots / f"post-cards-{width}.png")
    await expect(page.get_by_role("img", name="Blue sample")).to_be_visible()
    await expect(page.get_by_role("img", name="Blue sample")).to_have_js_property("naturalWidth", 16)

    # "Use this draft" writes the draft's words into the message box and sends nothing.
    await first.get_by_role("button", name="Use this draft").click()
    composer: Locator = page.locator('textarea[aria-label^="Message for"]').last
    await expect(composer).to_have_value(UNTRUSTED_TEXT)
    await composer.fill("")


async def test_the_daemon_shows_cards_at_desktop_and_phone_widths_and_replays_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home: Path = own_home_of(tmp_path, monkeypatch)
    async with served(home) as (client, port, runtime):
        image: Path = runtime.workspace / "chart-preview.png"
        Image.new("RGB", (16, 8), "#305fca").save(image)
        provider: str = parse_model_ref(SCRIPTED_MODEL).provider
        show: ScriptedTurn = ScriptedTurn(
            text="", calls=(ScriptedCall(tool=SHOW_CARDS_TOOL, arguments={"cards": CARDS}),)
        )
        await runtime.router.register(provider, ScriptedProvider(provider, [show, FINISH, FINISH]))
        response: httpx.Response = await client.post(
            "/runs",
            headers=MAC,
            json={"goal": "Show cards", "model": SCRIPTED_MODEL, "approvals": "yolo", "goal_mode": False},
        )
        assert response.status_code == 201, response.text
        run_id: str = str(response.json()["id"])
        assert (await _done(runtime, run_id)).status == "done"
        events: list[EventRecord] = await runtime.store.events_of_kind(run_id, CARDS_EVENT, 10)
        assert len(events) == 1
        assert events[0].data["version"] == 1
        assert not await runtime.store.events_of_kind(run_id, "approval_requested", 10)
        cards_event_id: int = events[0].id
        await runtime.store.add_event(
            run_id,
            "post_draft_settled",
            {
                "cards_event_id": cards_event_id,
                "card_index": 2,
                "status": "published",
                "text": "Unverified destination",
                "url": "https://example.test/example/status/123456",
            },
        )
        await runtime.store.add_event(
            run_id,
            "post_draft_settled",
            {"cards_event_id": cards_event_id, "card_index": 3, "status": "cancelled"},
        )
        await runtime.store.add_event(
            run_id,
            "post_draft_settled",
            {
                "cards_event_id": cards_event_id,
                "card_index": 2,
                "status": "published",
                "text": POSTED_TEXT,
                "url": POST_URL,
            },
        )

        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
            try:
                page: Page = await browser.new_page(reduced_motion="reduce")
                await page.add_init_script(f'localStorage.setItem("dot.token", {json.dumps(TOKEN)})')
                errors: list[str] = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                address: str = f"http://127.0.0.1:{port}/#/runs/{run_id}"
                for width, scheme in ((1280, "light"), (390, "dark")):
                    await page.set_viewport_size({"width": width, "height": 900})
                    await page.emulate_media(color_scheme=scheme)
                    if width == 1280:
                        await page.goto(address, wait_until="commit")
                    else:
                        await page.reload(wait_until="commit")
                    await _check_cards(page, width, tmp_path)

                # A tap on a choice writes its words into the composer and starts nothing: what a run wrote, a run that
                # read a hostile page included, never goes out as the owner's word on a tap (item 1967's review).
                started: list[str] = []
                page.on("request", lambda request: started.append(request.url) if request.method == "POST" else None)
                await page.get_by_role("button", name=CHOICE).click()
                composer: Locator = page.locator('textarea[aria-label^="Message for"]').last
                await expect(composer).to_have_value(CHOICE)
                assert page.url.endswith(run_id) and not [url for url in started if url.endswith("/runs")], started
                await composer.press("Enter")
                await page.wait_for_url(lambda url: "#/runs/" in url and not url.endswith(run_id), wait_until="commit")
                next_id: str = page.url.rpartition("/")[2]
                assert (await _done(runtime, next_id)).goal == CHOICE
                await expect(page.get_by_role("img", name=f"{TITLE}, bar chart")).to_be_visible()
                await expect(page.get_by_role("group", name="Posts").locator("article")).to_have_count(3)
                await expect(page.get_by_role("article", name="Post on X by @example")).to_be_visible()
                assert not errors, errors
            finally:
                await browser.close()
