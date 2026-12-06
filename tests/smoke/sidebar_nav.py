"""Where a smoke test finds the sidebar's chats: one step in from the bots (item 2701).

The sidebar's body is the list of bots, as the phone's home is. A bot's chats (Pinned, the days, the folds of Dot's
work and of iMessage, Select, a chat's menu) are in its All chats, which a bot's row menu opens and which a Back
button leaves. A test that reads or clicks a chat's row in the sidebar calls `open_all_chats` first.
"""

import re

from playwright.async_api import Locator, Page, expect


async def open_all_chats(page: Page, bot: str = "Dot") -> None:
    """Open the All chats of `bot` (by the name its row shows), so that the sidebar lists that bot's chats.

    Does nothing when they are open already; from another bot's All chats it goes back first. A row's menu button is
    drawn out of sight until the pointer rests on it (and on a touch screen always), so it is clicked by the page's own
    event, which both reach.
    """
    sidebar: Locator = page.locator("#sidebar")
    head: Locator = sidebar.locator(".side-scope-head")
    if await head.is_visible():
        if bot in await head.locator(".side-scope-title").inner_text():
            return
        await head.get_by_role("button", name="Back to the bots").click()
    row: Locator = sidebar.locator(".side-bot-row").filter(
        has=page.locator(".side-bot-name", has_text=re.compile(f"^{re.escape(bot)}$"))
    )
    await row.get_by_role("button", name=f"Actions for {bot}").dispatch_event("click")
    await page.get_by_role("menuitem", name="All chats").click()
    await expect(head).to_be_visible()


async def back_to_bots(page: Page) -> None:
    """Leave an All chats for the list of bots; does nothing on the list of bots."""
    head: Locator = page.locator("#sidebar .side-scope-head")
    if await head.is_visible():
        await head.get_by_role("button", name="Back to the bots").click()
        await expect(head).to_be_hidden()
