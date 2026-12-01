"""The wait for a phone's touch screen in a browser test (item 1024): app.css gives a field its 16 px under
`(pointer: coarse)` only, and an emulated phone reports its touch screen some frames after its page opens. A browser
that never reports one fails the test with what it reports instead (item 2279): the failure is seen on GitHub's runners
alone (run 46518930127, after five forms of the same page had their touch screen), and said nothing of why."""

import time
from typing import TypedDict

from playwright.async_api import Page

# How many frames a page is given to report its touch screen (about 5 s at 60 frames a second).
COARSE_FRAMES: int = 300
# Whether the page's style sheets see a touch screen, read at the next frame.
_COARSE_NEXT_FRAME: str = (
    "() => new Promise((done) => requestAnimationFrame(() => done(matchMedia('(pointer: coarse)').matches)))"
)
# What the browser says of its screen and its page: whether the phone's emulation is gone whole (no touch points, a
# window of another size), only the pointer's kind is, or the page was loaded anew (`loadedMsAgo`).
_SCREEN_AS_SEEN: str = """() => ({
  coarse: matchMedia('(pointer: coarse)').matches,
  anyCoarse: matchMedia('(any-pointer: coarse)').matches,
  fine: matchMedia('(pointer: fine)').matches,
  hover: matchMedia('(hover: hover)').matches,
  touchPoints: navigator.maxTouchPoints,
  touchEvents: 'ontouchstart' in window,
  width: window.innerWidth,
  height: window.innerHeight,
  ratio: window.devicePixelRatio,
  seen: document.visibilityState,
  loadedMsAgo: Math.round(performance.now()),
  address: location.href.replace(/token=[^&#]*/, 'token=…'),
})"""


class ScreenAsSeen(TypedDict):
    """What a page reports of its screen when it never reported a touch screen."""

    coarse: bool
    anyCoarse: bool
    fine: bool
    hover: bool
    touchPoints: int
    touchEvents: bool
    width: int
    height: int
    ratio: float
    seen: str
    loadedMsAgo: int
    address: str


async def touch_screen(page: Page, where: str) -> None:
    """Wait until the browser reports a touch screen to the page's style sheets, or fail saying what it reports."""
    began: float = time.monotonic()
    for _ in range(COARSE_FRAMES):
        if await page.evaluate(_COARSE_NEXT_FRAME):
            return
    waited: float = time.monotonic() - began
    seen: ScreenAsSeen = await page.evaluate(_SCREEN_AS_SEEN)
    raise AssertionError(
        f"{where}: the browser never reported a touch screen (pointer: coarse) in {COARSE_FRAMES} frames"
        f" ({waited:.1f} s); it reports {seen}"
    )
