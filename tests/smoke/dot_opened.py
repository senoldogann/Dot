"""Wait for Dot to open in a page before the test goes to another of its addresses (item 2482).

A page's load ends before Dot opens: ``i18n.js`` waits for its catalogue of words at its top (item 2447). When Dot opens
at an address that carries the key (``#token=...``, ``ui_url``), it takes the key out of the address with
``history.replaceState``; a navigation the test began meanwhile (``page.goto`` to ``#/controls``) is dropped by
Chromium, and the page stays on the chats (run 47056345991: the catalogue was asked for after the load, and the test's
``#/controls`` never came). Dot's shell is drawn once that write is done."""

from playwright.async_api import Page, expect


async def dot_opened(page: Page) -> None:
    """Wait until Dot has opened in ``page``: its shell is drawn, and it writes the address no more as it opens."""
    await expect(page.locator("#app > .shell")).to_have_count(1)
