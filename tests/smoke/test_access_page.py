"""Settings › Access in a browser (item 2623): the rows of what Dot can reach in three groups, each with its state in
words at its right, a step the owner can take in the accent; the iPhone's rows are what the paired phone last told
(item 2622), not links, with a line that says when; with no phone paired they lead to Settings › Devices. The same
page in Turkish, and on a phone's width. No network and no model service is used."""

from pathlib import Path

import httpx
import pytest
from phone_stand_ins import MAC, TOKEN, own_home_of, pair_phone, served
from playwright.async_api import Browser, Page, async_playwright, expect

from dotagent.server.links import ui_url

pytestmark = [pytest.mark.browser, pytest.mark.asyncio]


@pytest.fixture
def own_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return own_home_of(tmp_path, monkeypatch)


async def _page(browser: Browser, port: int, width: int, language: str) -> Page:
    page: Page = await browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
    await page.add_init_script(
        f"sessionStorage.setItem('dot.opened', '1'); localStorage.setItem('dot.uiLanguage', '{language}')"
    )
    await page.goto(ui_url("127.0.0.1", port, TOKEN))
    await page.goto(f"http://127.0.0.1:{port}/#/settings/access")
    return page


async def test_access_says_where_each_row_stands(own_home: Path) -> None:
    async with served(own_home) as (client, port, runtime), async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            page: Page = await _page(browser, port, 1280, "en")
            rows = page.locator(".access-row")
            await expect(rows).to_have_count(10)
            await expect(page.locator("nav.crumbs")).to_have_text("Settings/Access")
            # No phone paired: the iPhone's rows say so, in the accent, and lead to Settings › Devices.
            contacts = page.locator(".access-row[data-row='contacts']")
            await expect(contacts).to_contain_text("No iPhone paired")
            await expect(contacts.locator(".access-step")).to_have_count(1)
            assert await contacts.get_attribute("href") == "#/settings/phone"
            await expect(page.locator(".access-row[data-row='mail']")).to_contain_text("Set up on your Mac")
            await expect(page.locator(".access-row[data-row='asks']")).to_contain_text("Auto-accept edits")
            await expect(page.locator(".access-row[data-row='browser']")).to_contain_text("Dot's own Chrome")
            await expect(page.locator(".access-row[data-row='passwords']")).to_contain_text("None yet")
            await expect(page.locator(".access-told")).to_have_count(0)

            # A phone paired that told: its states, not links, and when it told.
            _, phone = await pair_phone(client)
            told: httpx.Response = await client.put(
                "/phone/access",
                json={"calendars": "allowed", "contacts": "limited", "location": "denied"},
                headers=phone,
            )
            assert told.status_code == 204, told.text
            await page.reload()
            await expect(contacts).to_contain_text("Limited access")
            assert await contacts.evaluate("(row) => row.tagName") == "DIV"
            await expect(page.locator(".access-row[data-row='calendar']")).to_contain_text("Connected")
            await expect(page.locator(".access-row[data-row='location']")).to_contain_text("Off in iPhone Settings")
            await expect(page.locator(".access-row[data-row='devices']")).to_contain_text("1 added")
            await expect(page.locator(".access-told")).to_contain_text("As your iPhone said")
            # A permission not asked yet is a step the owner takes in Dot Next.
            asked: httpx.Response = await client.put(
                "/phone/access",
                json={"calendars": "not_asked", "contacts": "limited", "location": "denied"},
                headers=phone,
            )
            assert asked.status_code == 204, asked.text
            await page.reload()
            calendar = page.locator(".access-row[data-row='calendar']")
            await expect(calendar).to_contain_text("Connect in Dot Next")
            await expect(calendar.locator(".access-step")).to_have_count(1)
            assert (await client.get("/access", headers=MAC)).status_code == 200

            # A Mac row opens its page.
            await page.locator(".access-row[data-row='passwords']").click()
            await expect(page).to_have_url(f"http://127.0.0.1:{port}/#/settings/vault")

            # Turkish, at a phone's width: the same rows in the app's formal Turkish, and no row wider than the screen.
            narrow: Page = await _page(browser, port, 390, "tr")
            await expect(narrow.locator(".access-row")).to_have_count(10)
            await expect(narrow.locator(".access-row[data-row='contacts']")).to_contain_text("Sınırlı erişim")
            await expect(narrow.locator(".access-row[data-row='calendar']")).to_contain_text("Dot Next'te bağlanın")
            wide: int = await narrow.evaluate("() => document.documentElement.scrollWidth")
            assert wide <= 390, wide
        finally:
            await browser.close()
