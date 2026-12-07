"""A chat that opens stays at its newest message while rows settle late (the owner's report of 2026-12-07, item 2748's
second cause): a long chat whose card's picture arrives seconds after the page opened, longer than any short hold of
the foot, still shows its newest message in sight once the picture is there, and a reader who scrolled up before it
came is left where they were. Wide and at a phone's width, in Chrome."""

import asyncio
import json
import time
from pathlib import Path

import httpx
import pytest
from phone_stand_ins import MAC, TOKEN, own_home_of, served
from PIL import Image
from playwright.async_api import Page, Route, async_playwright

from dotagent.core.types import JsonArray
from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.runtime import Runtime
from dotagent.tools.cards import SHOW_CARDS_TOOL
from dotagent.tools.meta import FINISH_TOOL

pytestmark = [pytest.mark.browser, pytest.mark.asyncio]

_LONG: str = "\n\n".join(f"Paragraph {index} of a long answer the reader can scroll through." for index in range(30))
_CARDS: JsonArray = [
    {"kind": "image_gallery", "title": "Reference", "images": [{"path": "tall.png", "alt": "A tall picture"}]},
]
# The picture arrives this long after the page asked for it: past the foot's first hold of two and a half seconds.
_LATE_S: float = 3.6
# How far the newest message's foot may stand below the visible part of the conversation.
_FOOT_SLACK_PX: int = 2

# Where the newest message's foot stands against the part of the conversation in sight (above the composer).
_NEWEST: str = """() => {
  const thread = document.querySelector('.run-thread');
  const box = thread && thread.scrollHeight > thread.clientHeight + 4 ? thread : document.scrollingElement;
  const composer = document.querySelector('.run-main .dock');
  const boxBottom = box === document.scrollingElement ? window.innerHeight : box.getBoundingClientRect().bottom;
  const bottom = composer ? Math.min(boxBottom, composer.getBoundingClientRect().top) : boxBottom;
  const nodes = [...document.querySelectorAll('[data-message]')].filter((n) => n.getBoundingClientRect().height > 0);
  const last = nodes[nodes.length - 1];
  const picture = document.querySelector('.chat-card-media img');
  return last ? {
    foot: Math.round(last.getBoundingClientRect().bottom - bottom),
    picture: picture ? Math.round(picture.getBoundingClientRect().height) : null,
  } : null;
}"""
_SCROLL_TOP: str = """() => {
  const thread = document.querySelector('.run-thread');
  const box = thread && thread.scrollHeight > thread.clientHeight + 4 ? thread : document.scrollingElement;
  return box.scrollTop;
}"""


async def _opened(page: Page, address: str, late: asyncio.Event) -> None:
    """Opens the chat with its picture held back until ``late`` is set."""

    async def hold(route: Route) -> None:
        await late.wait()
        await route.continue_()

    await page.route("**/api/images/**", hold)
    await page.goto(address, wait_until="commit")
    await page.wait_for_selector(".run-main [data-message]", timeout=15000)
    # Safari's engine has no scroll anchoring (item 1165), which keeps a foot in place in Chrome when a row above it
    # grows; the page must hold the foot itself, so it is put off here to show what Safari shows.
    await page.evaluate(
        "() => { for (const box of [document.documentElement, document.body, document.querySelector('.run-thread')])"
        " box?.style.setProperty('overflow-anchor', 'none'); }"
    )


async def _finished_chat(client: httpx.AsyncClient, runtime: Runtime) -> str:
    """A finished run that showed a card with a tall picture, then gave a long answer: its id."""
    Image.new("RGB", (400, 600), "#305fca").save(runtime.workspace / "tall.png")
    provider: str = parse_model_ref(SCRIPTED_MODEL).provider
    script: list[ScriptedTurn] = [
        ScriptedTurn(text="", calls=(ScriptedCall(tool=SHOW_CARDS_TOOL, arguments={"cards": _CARDS}),)),
        ScriptedTurn(text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": _LONG, "success": True}),)),
    ]
    await runtime.router.register(provider, ScriptedProvider(provider, script))
    response = await client.post(
        "/runs",
        headers=MAC,
        json={"goal": "Show the picture", "model": SCRIPTED_MODEL, "approvals": "yolo", "goal_mode": False},
    )
    assert response.status_code == 201, response.text
    run_id: str = str(response.json()["id"])
    deadline: float = time.monotonic() + 30
    while (await runtime.store.get_run(run_id)).finished_at is None:
        assert time.monotonic() < deadline, "the run did not finish"
        await asyncio.sleep(0.05)
    return run_id


async def _picture_came(page: Page, late: asyncio.Event) -> None:
    late.set()
    await page.wait_for_function(
        "() => (document.querySelector('.chat-card-media img')?.naturalWidth ?? 0) > 0", timeout=15000
    )
    await page.wait_for_timeout(300)


async def test_a_chat_stays_at_its_newest_message_while_a_picture_arrives_late(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home: Path = own_home_of(tmp_path, monkeypatch)
    async with served(home) as (client, port, runtime):
        address: str = f"http://127.0.0.1:{port}/#/runs/{await _finished_chat(client, runtime)}"
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
            try:
                for width in (1280, 390):
                    phone: bool = width < 500
                    context = await browser.new_context(
                        viewport={"width": width, "height": 800},
                        is_mobile=phone,
                        has_touch=phone,
                        reduced_motion="reduce",
                    )
                    await context.add_init_script(f"localStorage.setItem('dot.token', {json.dumps(TOKEN)})")
                    page: Page = await context.new_page()
                    errors: list[str] = []
                    page.on("pageerror", lambda error, errors=errors: errors.append(str(error)))
                    late = asyncio.Event()
                    await _opened(page, address, late)
                    await page.wait_for_timeout(400)
                    before = await page.evaluate(_NEWEST)
                    assert before is not None and before["foot"] <= _FOOT_SLACK_PX, (width, "opened at the end", before)
                    # Past the first hold, the picture comes and the card grows above the newest message.
                    await page.wait_for_timeout(int(_LATE_S * 1000))
                    await _picture_came(page, late)
                    after = await page.evaluate(_NEWEST)
                    assert after is not None and (after["picture"] or 0) > 100, (width, "the picture came", after)
                    assert after["foot"] <= _FOOT_SLACK_PX, (width, "the newest message is still in sight", after)
                    assert errors == [], errors
                    await context.close()
            finally:
                await browser.close()


async def test_a_reader_who_scrolled_up_is_not_pulled_down_by_a_late_picture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home: Path = own_home_of(tmp_path, monkeypatch)
    async with served(home) as (client, port, runtime):
        address: str = f"http://127.0.0.1:{port}/#/runs/{await _finished_chat(client, runtime)}"
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
            try:
                context = await browser.new_context(viewport={"width": 1280, "height": 800}, reduced_motion="reduce")
                await context.add_init_script(f"localStorage.setItem('dot.token', {json.dumps(TOKEN)})")
                page: Page = await context.new_page()
                late = asyncio.Event()
                await _opened(page, address, late)
                await page.wait_for_timeout(400)
                await page.mouse.move(600, 400)
                await page.mouse.wheel(0, -300)
                await page.wait_for_timeout(300)
                top: float = await page.evaluate(_SCROLL_TOP)
                await _picture_came(page, late)
                assert await page.evaluate(_SCROLL_TOP) == top, "the reader's place held"
                newest = await page.evaluate(_NEWEST)
                assert newest is not None and newest["foot"] > _FOOT_SLACK_PX, ("not pulled to the end", newest)
            finally:
                await browser.close()
