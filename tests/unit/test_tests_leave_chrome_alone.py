"""No test starts the owner's Chrome (item 2774).

While any process of the Google Chrome app runs, macOS takes the app for running: a click on its Dock icon, or a link
opened in the default browser, then brings forward a windowless instance and shows nothing. Two headless Chromes of a
test run and one orphan of an earlier one did that on the owner's Mac. A test runs Playwright's bundled Chromium, and
tests/conftest.py makes that so: the configuration a test loads names it, and Playwright refuses to launch the owner's.
"""

import re
import tomllib
from pathlib import Path

import pytest
from playwright._impl._browser_type import BrowserType

from dotagent.browser.channels import is_real_chrome
from dotagent.config import load_config, load_default_config

_TESTS: Path = Path(__file__).resolve().parents[1]
# The files that name the owner's Chrome on purpose: this one and the one of the channels themselves.
_NAMING_IT: frozenset[str] = frozenset({"test_tests_leave_chrome_alone.py", "test_browser_channels.py", "conftest.py"})
_CHROME_PROGRAM: str = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def test_the_configuration_a_test_loads_names_no_chrome_of_the_owners(tmp_path: Path) -> None:
    assert not is_real_chrome(load_default_config().browser.channel)
    settings: Path = tmp_path / "config.toml"
    settings.write_text("[browser]\nheadless = true\n", encoding="utf-8")
    assert not is_real_chrome(load_config(settings).browser.channel)
    assert not is_real_chrome(load_config(tmp_path / "none.toml").browser.channel)


def test_the_packaged_default_is_still_the_owners_chrome() -> None:
    """The product keeps ``chrome`` as its default: the tests' own channel is laid over it, not written into it."""
    packaged: Path = Path(__file__).resolve().parents[2] / "src" / "dotagent" / "defaults.toml"
    assert tomllib.loads(packaged.read_text(encoding="utf-8"))["browser"]["channel"] == "chrome"


@pytest.mark.parametrize("channel", ["chrome", "chrome-beta", "chrome-canary"])
async def test_a_launch_on_a_chrome_of_the_owners_fails_before_anything_starts(channel: str) -> None:
    with pytest.raises(AssertionError, match="launched the owner's Chrome"):
        await BrowserType.launch(None, channel=channel, headless=True)  # type: ignore[arg-type]
    with pytest.raises(AssertionError, match="launched the owner's Chrome"):
        await BrowserType.launch_persistent_context(None, "/nonexistent", channel=channel)  # type: ignore[arg-type]


async def test_a_launch_of_the_program_in_applications_fails_before_anything_starts() -> None:
    with pytest.raises(AssertionError, match="launched the owner's Chrome"):
        await BrowserType.launch(None, executable_path=_CHROME_PROGRAM, headless=True)  # type: ignore[arg-type,call-arg]


def _test_sources() -> list[Path]:
    return [path for path in sorted(_TESTS.rglob("*.py")) if path.name not in _NAMING_IT]


def test_no_test_names_the_owners_chrome() -> None:
    """A test that asks for ``channel="chrome"``, the ``CHROME_APP`` or the program of a sign-in window without one of
    its own would start the owner's Chrome on a Mac that has it."""
    found: list[str] = []
    for path in _test_sources():
        text: str = path.read_text(encoding="utf-8")
        for pattern in (r'channel\s*=\s*"chrome', r"\bCHROME_APP\b"):
            found += [f"{path.relative_to(_TESTS)}: {match.group(0)}" for match in re.finditer(pattern, text)]
        for call in re.finditer(r"\bchrome_arguments\(", text):
            depth: int = 1
            end: int = call.end()
            while depth and end < len(text):
                depth += {"(": 1, ")": -1}.get(text[end], 0)
                end += 1
            if "binary=" not in text[call.end() : end]:
                found.append(f"{path.relative_to(_TESTS)}: chrome_arguments( with no binary=")
    assert found == [], "a test starts the owner's Chrome; use Playwright's bundled Chromium: " + "; ".join(found)
