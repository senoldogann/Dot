"""Conversation cards travel through the real daemon to desktop and phone browsers; a post card's Share follows what
the daemon says of it (item 2358)."""

import asyncio
import json
import re
import time
from pathlib import Path

import httpx
import pytest
from phone_stand_ins import MAC, TOKEN, own_home_of, served
from PIL import Image
from playwright.async_api import Browser, Locator, Page, Route, async_playwright, expect

from dotagent.core.types import JsonArray, JsonObject
from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.posts.shares import POST_DRAFT_SETTLED_EVENT
from dotagent.runtime import Runtime
from dotagent.store.models import EventRecord, RunRecord
from dotagent.tools.cards import CARDS_EVENT, SHOW_CARDS_TOOL
from dotagent.tools.meta import FINISH_TOOL

pytestmark = [pytest.mark.browser, pytest.mark.asyncio]
TITLE: str = "Visits by month"
REVENUE: str = "Revenue by quarter"
TIME: str = "Where the time goes"
SPREAD: str = "Spread"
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
# Three more charts, shown by a second call of the run before it finishes (a call shows six cards at most): a line on
# values near each other in the millions, where the y labels are their widest and the plot's gutter must leave every one
# inside the card; a pie whose legend names each slice; and a scatter whose x values come out of order (item 2672).
CHARTS: JsonArray = [
    {
        "kind": "chart",
        "title": REVENUE,
        "chart_type": "line",
        "x": ["Jan", "Feb", "Mar"],
        "series": [{"name": "Revenue", "values": [1_234_567, 1_234_568, 1_234_560]}],
        "unit": "euros",
    },
    {
        "kind": "chart",
        "title": TIME,
        "chart_type": "pie",
        "x": ["Build", "Read", "Write", "Check", "Rest"],
        "series": [{"name": "Hours", "values": [34, 18, 12, 9, 5]}],
        "unit": "hours",
    },
    {
        "kind": "chart",
        "title": SPREAD,
        "chart_type": "scatter",
        "x": [3, 1, 2, 2],
        "series": [{"name": "Value", "values": [10, 20, 30, 40]}],
    },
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


async def _check_cards(page: Page, width: int, scheme: str, shots: Path) -> None:
    chart: Locator = page.get_by_role("img", name=f"{TITLE}, bar chart")
    await expect(chart).to_be_visible(timeout=90_000)
    await expect(chart.locator("rect")).to_have_count(3)
    # The card is the app's own (item 2672): the phone's section corner on a surface, the chart drawn in the card's
    # pixels (so its ticks stay the UI's text size at 390 and 1,280) with a legend, and nothing past the card's edge.
    card: Locator = page.locator(".chat-card.chat-chart").first
    radius: float = await card.evaluate("(node) => parseFloat(getComputedStyle(node).borderTopLeftRadius)")
    section: float = await page.evaluate(
        "() => parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--radius-section'))"
    )
    assert abs(radius - section) < 0.5, (radius, section)
    # The chart is drawn in the card's pixels a frame after the card is laid out; give that frame its moment rather than
    # reading the fallback width a re-render could still be replacing.
    matches: bool = False
    deadline: float = time.monotonic() + 5
    while time.monotonic() < deadline:
        matches = await chart.evaluate(
            "(node) => Math.abs(node.getBoundingClientRect().width - parseFloat(node.getAttribute('width'))) < 1"
        )
        if matches:
            break
        await asyncio.sleep(0.05)
    assert matches
    smallest: float = await chart.evaluate(
        "(node) => Math.min(...[...node.querySelectorAll('text')]"
        ".map((tick) => parseFloat(getComputedStyle(tick).fontSize)))"
    )
    assert smallest >= 11, smallest
    assert await chart.evaluate(
        "(node) => node.getBoundingClientRect().right <= node.closest('.chat-card').getBoundingClientRect().right + 0.5"
    )
    await expect(card.locator(".chat-chart-legend li")).to_have_count(1)
    await expect(card.locator(".chat-chart-legend")).to_contain_text("Visits")
    # A large value's y label is as wide as its text, and the plot's left gutter follows it: a fixed gutter clipped
    # "1.235M" at 11 px and worse at 13. This line sits on near-equal millions, where the labels are their widest.
    large: Locator = page.get_by_role("img", name=f"{REVENUE}, line chart")
    await expect(large).to_be_visible()
    leftmost: float = await large.evaluate(
        "(node) => Math.min(...[...node.querySelectorAll('g text')].map((tick) => tick.getBBox().x))"
    )
    assert leftmost >= 0, leftmost
    # A pie's legend names every slice with its value and share, so a reader has the numbers without the arc.
    pie: Locator = page.get_by_role("img", name=f"{TIME}, pie chart")
    await expect(pie).to_be_visible()
    pie_card: Locator = pie.locator("xpath=../..")
    await expect(pie_card.locator(".chat-chart-legend li")).to_have_count(5)
    await expect(pie_card.locator(".chat-chart-legend")).to_contain_text("Build")
    # The value is locale-free; the share's sign is all a test can name without pinning the Mac's locale.
    await expect(pie_card.locator(".chat-chart-legend")).to_contain_text("34")
    await expect(pie_card.locator(".chat-chart-legend")).to_contain_text("%")
    # A scatter's x axis is its distinct values in order, not one label per point in the order the points were written.
    spread: Locator = page.get_by_role("img", name=f"{SPREAD}, scatter chart")
    await expect(spread).to_be_visible()
    x_labels: list[str] = await spread.evaluate(
        "(node) => [...node.children].filter((child) => child.tagName.toLowerCase() === 'text')"
        ".map((child) => child.textContent)"
    )
    assert x_labels == ["1", "2", "3"], x_labels
    if width == 1280 and scheme == "light":
        # A larger type scale widens the measured labels: the chart must redraw its gutter, not clip them (item 2672).
        await page.evaluate("() => document.documentElement.style.setProperty('--type-scale', '1.15')")
        await page.wait_for_function(
            """() => {
              const svg = [...document.querySelectorAll('svg[role="img"]')].find((node) =>
                node.getAttribute('aria-label')?.startsWith('Revenue by quarter'));
              if (!svg) return false;
              const labels = [...svg.querySelectorAll('g text')];
              return labels.length > 0 && parseFloat(getComputedStyle(labels[0]).fontSize) > 11.5
                && labels.every((label) => label.getBBox().x >= 0);
            }""",
            timeout=5_000,
        )
        await page.evaluate("() => document.documentElement.style.removeProperty('--type-scale')")
    await card.get_by_text("Chart data", exact=True).click()
    await expect(card.get_by_role("cell", name="9", exact=True)).to_be_visible()
    carousel: Locator = page.get_by_role("group", name="Posts")
    await expect(carousel.locator("article")).to_have_count(3)
    assert await carousel.evaluate("(node) => node.scrollWidth > node.clientWidth")
    assert await page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth")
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
    await carousel.screenshot(path=shots / f"post-cards-{width}-{scheme}.png")
    await expect(page.get_by_role("img", name="Blue sample")).to_be_visible()
    await expect(page.get_by_role("img", name="Blue sample")).to_have_js_property("naturalWidth", 16)

    # A draft's foot is Discard and Share; "Use this draft", in the card's menu, writes the draft's words into the
    # message box and sends nothing (item 2358).
    await expect(first.get_by_role("button", name="Discard")).to_be_enabled()
    await expect(first.get_by_role("button", name="Share")).to_be_enabled()
    await first.get_by_role("button", name="More for this post").click()
    await page.get_by_role("menuitem", name="Use this draft").click()
    composer: Locator = page.locator('textarea[aria-label^="Message for"]').last
    await expect(composer).to_have_value(UNTRUSTED_TEXT)
    await composer.fill("")


async def _shot_both(page: Page, card: Locator, shots: Path, name: str) -> None:
    """The card in the dark and the light scheme, at the page's width, as ``post-share-<name>-<scheme>.png``."""
    await card.evaluate("(node) => node.scrollIntoView({ block: 'center' })")
    for scheme in ("dark", "light"):
        await page.emulate_media(color_scheme=scheme)
        await card.screenshot(path=shots / f"post-share-{name}-{scheme}.png")


async def _check_share(page: Page, runtime: Runtime, run_id: str, cards_event_id: int, shots: Path) -> None:
    """Share on the first draft through a stand-in of the share routes (the real route and its run are
    tests/smoke/test_post_shares.py's): the daemon asks which X account to post as, the owner's yes goes with the
    handle, and the card follows what it hears of the share on the lifecycle stream: queued with its time and Cancel,
    sharing, failed with Try again, queued again, may have been posted with Open profile, posted with Open on X."""
    pressed: list[JsonObject] = []
    due: float = time.time() + 1800

    def record(state: str) -> JsonObject:
        return {
            "id": "shr_1",
            "run_id": run_id,
            "event_id": cards_event_id,
            "card_index": 1,
            "platform": "x",
            "handle": "owner_x",
            "text": UNTRUSTED_TEXT,
            "state": state,
            "due_at": due,
            "url": None,
            "error": None,
        }

    async def press(route: Route) -> None:
        body: JsonObject = json.loads(route.request.post_data or "{}")
        pressed.append(body)
        if body.get("handle") is None:
            asked: JsonObject = {
                "message": "no X account of yours is set: say which one to post as",
                "context": {"platform": "x", "needs_handle": True, "suggested": ""},
            }
            await route.fulfill(status=422, content_type="application/json", body=json.dumps(asked))
            return
        await route.fulfill(status=200, content_type="application/json", body=json.dumps(record("queued")))

    async def retry(route: Route) -> None:
        pressed.append({"retry": route.request.url})
        await route.fulfill(status=200, content_type="application/json", body=json.dumps(record("queued")))

    async def settled(status: str, **more: str | float | None) -> None:
        data: JsonObject = {
            "cards_event_id": cards_event_id,
            "card_index": 1,
            "status": status,
            "share_id": "shr_1",
            "handle": "owner_x",
            "url": None,
            "error": None,
            "due_at": None,
        }
        data.update(more)
        await runtime.bus.emit(run_id, POST_DRAFT_SETTLED_EVENT, data, True)

    await page.route("**/api/post-shares", press)
    await page.route("**/api/post-shares/shr_1/retry", retry)
    card: Locator = page.get_by_role("group", name="Posts").locator("article").first
    await card.get_by_role("button", name="Share").click()
    await expect(card.get_by_text("Which X account should Dot post as?")).to_be_visible()
    await _shot_both(page, card, shots, "ask")
    await card.get_by_role("textbox", name="Your X handle").fill("@owner_x")
    await card.get_by_role("button", name="Share").click()
    await expect(card.get_by_text(re.compile(r"^Shares at \d"))).to_be_visible()
    await expect(card.get_by_role("button", name="Cancel")).to_be_visible()
    assert [entry.get("handle") for entry in pressed] == [None, "owner_x"], pressed
    assert pressed[1] == {
        "run_id": run_id,
        "event_id": cards_event_id,
        "card_index": 1,
        "action": "share",
        "handle": "owner_x",
    }
    await _shot_both(page, card, shots, "queued")
    await settled("sharing")
    await expect(card.get_by_text("Sharing…")).to_be_visible()
    await expect(card.get_by_role("button", name="Cancel")).to_have_count(0)
    await _shot_both(page, card, shots, "sharing")
    await settled("failed", error="The page asked for a sign-in, so nothing was posted.")
    await expect(card.get_by_text("The page asked for a sign-in, so nothing was posted.")).to_be_visible()
    await _shot_both(page, card, shots, "failed")
    await card.get_by_role("button", name="Try again").click()
    await expect(card.get_by_text(re.compile(r"^Shares at \d"))).to_be_visible()
    assert pressed[-1] == {"retry": pressed[-1]["retry"]} and str(pressed[-1]["retry"]).endswith("/shr_1/retry")
    # The card draws what it hears: a share that may have been posted, then one posted at its own address.
    await settled("unknown", error="The share ended after a click that posts.")
    await expect(card.get_by_text("May have been posted: look at your profile.")).to_be_visible()
    await expect(card.get_by_role("link", name="Open profile")).to_have_attribute("href", "https://x.com/owner_x")
    await _shot_both(page, card, shots, "unknown")
    await settled("published", url="https://x.com/owner_x/status/77", text=UNTRUSTED_TEXT)
    await expect(card.locator(".post-name")).to_have_text("Posted")
    await expect(card.get_by_role("link", name="Open on X")).to_have_attribute(
        "href", "https://x.com/owner_x/status/77"
    )
    await expect(card.get_by_role("button", name="Share")).to_have_count(0)
    await _shot_both(page, card, shots, "published")
    await page.unroute("**/api/post-shares")
    await page.unroute("**/api/post-shares/shr_1/retry")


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
        more: ScriptedTurn = ScriptedTurn(
            text="", calls=(ScriptedCall(tool=SHOW_CARDS_TOOL, arguments={"cards": CHARTS}),)
        )
        await runtime.router.register(provider, ScriptedProvider(provider, [show, more, FINISH, FINISH]))
        response: httpx.Response = await client.post(
            "/runs",
            headers=MAC,
            json={"goal": "Show cards", "model": SCRIPTED_MODEL, "approvals": "yolo", "goal_mode": False},
        )
        assert response.status_code == 201, response.text
        run_id: str = str(response.json()["id"])
        assert (await _done(runtime, run_id)).status == "done"
        events: list[EventRecord] = await runtime.store.events_of_kind(run_id, CARDS_EVENT, 10)
        assert len(events) == 2
        assert all(event.data["version"] == 1 for event in events)
        assert not await runtime.store.events_of_kind(run_id, "approval_requested", 10)
        cards_event_id: int = min(event.id for event in events)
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
                for width, scheme in ((1280, "light"), (1280, "dark"), (390, "light"), (390, "dark")):
                    await page.set_viewport_size({"width": width, "height": 900})
                    await page.emulate_media(color_scheme=scheme)
                    # The first size opens the chat; each other loads it again, so every size starts from a fresh
                    # page (a second goto to the same address with a hash is the same page, its Chart data still open).
                    if page.url == address:
                        await page.reload(wait_until="commit")
                    else:
                        await page.goto(address, wait_until="commit")
                    await _check_cards(page, width, scheme, tmp_path)
                await _check_share(page, runtime, run_id, cards_event_id, tmp_path)
                await page.emulate_media(color_scheme="dark")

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
