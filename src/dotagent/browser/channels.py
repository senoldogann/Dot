"""Which Chrome Dot's browser runs on (item 2774).

While any process of an app bundle runs, macOS takes that app for running: a click on its Dock icon, or a link opened in
the default browser, then brings forward the windowless instance and shows nothing. So Dot keeps its processes out of
the owner's own Google Chrome app where it can:

- Dot's headless sessions (no window shown to the owner) run on Playwright's bundled Chromium, a program of another
  bundle (:func:`launch_channel`), where it is installed;
- the visible browser and the sign-in window keep a real Chrome (sites such as Google refuse automated or test
  browsers), and ``[browser] channel`` says which: ``chrome`` (the default, the owner's own Chrome), ``chrome-beta`` or
  ``chrome-canary``, which are apps of their own, with a Dock icon of their own, so that Dot's windows no longer take
  over the owner's Chrome.

The cookies of the profile are encrypted with the key of the profile's keychain (see ``keychain``). With the mock
keychain that key is a fixed one that does not depend on which program uses it, so a headless session on the bundled
Chromium reads what the sign-in window (a real Chrome) wrote. With the system keychain (a profile ``dotx browser
import-chrome`` filled) the key is the one macOS keeps for "Chrome Safe Storage", which only that Chrome may read: the
headless session stays on the configured real Chrome.
"""

from pathlib import Path

from dotagent.browser.keychain import KeychainMode

# The channels whose Chrome is an app in /Applications, with the name of the app and of its program.
_APPS: dict[str, str] = {
    "chrome": "Google Chrome",
    "chrome-beta": "Google Chrome Beta",
    "chrome-canary": "Google Chrome Canary",
}

APPLICATIONS: Path = Path("/Applications")
DEFAULT_CHANNEL: str = "chrome"
# Playwright's channel for its bundled full Chromium.
BUNDLED_CHANNEL: str = "chromium"


def is_real_chrome(channel: str) -> bool:
    """Whether ``channel`` is a Chrome app of the owner's (not Playwright's bundled Chromium, nor another browser)."""
    return channel in _APPS


def chrome_app(channel: str) -> Path:
    """The app of the Chrome ``channel`` names, ``/Applications/Google Chrome.app`` for ``chrome``."""
    return APPLICATIONS / f"{_APPS.get(channel, _APPS[DEFAULT_CHANNEL])}.app"


def chrome_binary(channel: str) -> Path:
    """The program inside :func:`chrome_app`, which the sign-in window starts."""
    name: str = _APPS.get(channel, _APPS[DEFAULT_CHANNEL])
    return chrome_app(channel) / "Contents" / "MacOS" / name


def launch_channel(channel: str, headless: bool, keychain: KeychainMode, bundled_installed: bool = True) -> str:
    """The channel Playwright launches a session on. A headless session of a real Chrome channel runs on Playwright's
    bundled Chromium (the ``chromium`` channel: the full Chromium in its new headless mode, which marks its profile with
    a ``SingletonLock`` as Chrome does, as the headless shell does not) when the profile's cookies are encrypted with
    the mock keychain (see the module's note) and the bundled Chromium is installed (``uv run playwright install
    chromium``); everything else runs on ``channel``."""
    if headless and keychain == "mock" and bundled_installed and is_real_chrome(channel):
        return BUNDLED_CHANNEL
    return channel
