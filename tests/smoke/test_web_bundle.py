"""A cold localhost comparison of source modules and the packaged interface."""

import shutil
import subprocess
import time
from pathlib import Path
from statistics import median
from urllib.parse import urlsplit

import pytest
from dock_scenario import Scene, read_login, scene
from playwright.async_api import BrowserType, Page, Request, async_playwright, expect

from dotagent.server.app import STATIC_DIR
from dotagent.server.links import ui_url

pytestmark = [pytest.mark.browser, pytest.mark.asyncio]


@pytest.fixture
def bundled_static(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = Path(__file__).resolve().parents[2]
    static = tmp_path / "static"
    shutil.copytree(STATIC_DIR, static, ignore=shutil.ignore_patterns("bundle", ".*"))
    subprocess.run(["npm", "run", "build:web", "--", str(static)], cwd=root, check=True, timeout=60)
    monkeypatch.setattr("dotagent.server.app.STATIC_DIR", static)
    return static


async def _open(chromium: BrowserType, server: Scene, bundled: bool) -> tuple[set[str], float]:
    browser = await chromium.launch(headless=True)
    try:
        page: Page = await browser.new_page(service_workers="block")
        await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
        scripts: set[str] = set()
        errors: list[str] = []

        def script(request: Request) -> None:
            path = urlsplit(request.url).path
            if path.endswith(".js"):
                scripts.add(path)

        page.on("request", script)
        page.on("pageerror", lambda error: errors.append(str(error)))
        started = time.monotonic()
        await page.goto(ui_url("127.0.0.1", server.port, server.token))
        await expect(page.locator(".composer textarea").first).to_be_visible(timeout=15_000)
        elapsed = (time.monotonic() - started) * 1000
        home = scripts.copy()
        if bundled:
            assert all(path.startswith("/bundle/") for path in home), home
        await page.evaluate("(id) => { location.hash = '#/runs/' + id; }", server.run.id)
        await expect(page.get_by_role("article", name="Answer").get_by_text("Done.")).to_be_visible(timeout=15_000)
        await page.evaluate("location.hash = '#/settings/memory'")
        await expect(page.get_by_label("Note", exact=True)).to_be_visible(timeout=15_000)
        assert any(path not in home for path in scripts), scripts
        assert errors == []
        return home, elapsed
    finally:
        await browser.close()


async def test_the_web_bundle_loads_the_home_with_at_most_ten_scripts(
    bundled_static: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert (bundled_static / "bundle/index.html").is_file()
    async with async_playwright() as playwright:
        sizes: list[int] = []
        times: list[float] = []
        login = await read_login()
        for bundled in (False, True):
            monkeypatch.setenv("DOT_WEB_SOURCE", "0" if bundled else "1")
            async with scene(login, "rest") as server:
                measurements = [await _open(playwright.chromium, server, bundled) for _ in range(3)]
            sizes.append(int(median(len(scripts) for scripts, _ in measurements)))
            times.append(median(elapsed for _, elapsed in measurements))
            if bundled:
                assert max(len(scripts) for scripts, _ in measurements) <= 10
        print(f"cold localhost home: {sizes[0]} → {sizes[1]} scripts, {times[0]:.1f} → {times[1]:.1f} ms")
        assert sizes[1] < sizes[0]
