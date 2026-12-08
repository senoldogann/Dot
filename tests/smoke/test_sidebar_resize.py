"""A docked sidebar resizes by pointer and keyboard and keeps its width per browser."""

from pathlib import Path

import pytest
from phone_stand_ins import TOKEN, own_home_of, served
from playwright.async_api import FloatRect, Locator, Page, async_playwright, expect

from dotagent.server.links import ui_url

pytestmark = [pytest.mark.browser, pytest.mark.asyncio]


async def _drag(page: Page, handle: Locator, delta: int, width: int) -> None:
    box: FloatRect | None = await handle.bounding_box()
    assert box is not None
    x: float = box["x"] + box["width"] / 2
    y: float = box["y"] + box["height"] / 2
    await page.mouse.move(x, y)
    await page.mouse.down()
    await page.mouse.move(x + delta, y, steps=6)
    # The panel follows before release, and the handle keeps capture outside its hit area.
    await expect(page.locator("#sidebar")).to_have_css("width", f"{width}px")
    await page.mouse.up()
    await expect(handle).to_have_attribute("aria-valuenow", str(width))


async def test_the_sidebar_keeps_its_width_and_only_resizes_when_docked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home: Path = own_home_of(tmp_path, monkeypatch)
    async with served(home) as (_, port, runtime), async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            page: Page = await browser.new_page(viewport={"width": 1280, "height": 800})
            await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
            await page.add_init_script("localStorage.setItem('dot.uiLanguage', 'tr')")
            await page.goto(ui_url("127.0.0.1", port, TOKEN))
            sidebar: Locator = page.locator("#sidebar")
            handle: Locator = page.get_by_role("separator", name="Kenar çubuğu genişliği")
            await expect(handle).to_be_visible(timeout=30_000)
            await expect(handle).to_have_attribute("aria-orientation", "vertical")
            await expect(handle).to_have_attribute("aria-valuemin", "220")
            await expect(handle).to_have_attribute("aria-valuemax", "480")
            await expect(sidebar).to_have_css("width", "280px")

            await _drag(page, handle, -160, 220)
            await _drag(page, handle, 500, 480)
            await _drag(page, handle, -120, 360)
            await page.reload()
            await expect(sidebar).to_have_css("width", "360px")

            await page.locator(".side-close").click()
            await expect(handle).to_have_count(0)
            await page.locator(".side-opener").click()
            await expect(sidebar).to_have_css("width", "360px")

            await handle.dblclick()
            await expect(sidebar).to_have_css("width", "280px")
            await handle.press("ArrowRight")
            await expect(sidebar).to_have_css("width", "296px")
            await handle.press("ArrowLeft")
            await expect(sidebar).to_have_css("width", "280px")
            await handle.press("Home")
            await expect(sidebar).to_have_css("width", "220px")
            await handle.press("End")
            await expect(sidebar).to_have_css("width", "480px")

            await page.set_viewport_size({"width": 900, "height": 800})
            await expect(handle).to_have_attribute("aria-valuemax", "405")
            await expect(sidebar).to_have_css("width", "405px")

            await page.set_viewport_size({"width": 390, "height": 844})
            await page.locator(".side-opener").click()
            await expect(sidebar).to_be_visible()
            await expect(handle).to_have_count(0)

            await page.set_viewport_size({"width": 1280, "height": 800})
            await expect(sidebar).to_have_css("width", "480px")
        finally:
            await browser.close()
