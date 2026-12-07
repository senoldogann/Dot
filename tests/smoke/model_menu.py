"""The composer's model menu (item 1044): the favourites and the providers on a rail, the models of the provider
pressed. The browser tests find it open through :func:`open_menu`."""

from playwright.async_api import Locator, Page


def open_menu(page: Page) -> Locator:
    """The model menu open now."""
    return page.locator(".composer-popover:has(> .model-picker):not([hidden])")
