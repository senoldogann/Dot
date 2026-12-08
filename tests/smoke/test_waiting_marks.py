"""The marks that say a run waits for the owner carry no yellow ground (item 2890): the stage bar's count of approvals,
the stage badge of a waiting chat, the "waiting" status badge and the approval card are drawn with no ground or one of
the theme's own tokens (the attention block's, item 2776), never the warning's fixed amber, and their ink reads at
4.5:1 on what stands behind them in every theme, light and dark. A real server, the page's own stylesheets."""

import asyncio
import time
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
import pytest_asyncio
from playwright.async_api import Browser, Page, async_playwright

from dotagent.agent.manager import RunManager
from dotagent.config import load_config
from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config
from dotagent.server.links import ui_url

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

TOKEN: str = "waiting-marks-token"
# The twelve palettes and the plain look, as `theme.js` names them (the same list as test_waiting_answer.py).
_THEMES: tuple[str, ...] = (
    "clean",
    "rose",
    "grove",
    "ocean",
    "ember",
    "iris",
    "midnight",
    "nord",
    "solarized",
    "sepia",
    "forest",
    "graphite",
    "contrast",
)
# Each mark as the page draws it, in the page's own document so that its stylesheets and tokens apply; the colours are
# read through a canvas pixel, so a `color-mix()` and a `light-dark()` come out as the plain rgb they draw as.
_MARKS: str = r"""async ([theme, scheme]) => {
  const { chooseTheme, chooseScheme } = await import("/js/theme.js");
  chooseTheme(theme);
  chooseScheme(scheme);
  await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  const pixel = (css) => {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 1;
    const context = canvas.getContext("2d", { willReadFrequently: true });
    context.clearRect(0, 0, 1, 1);
    context.fillStyle = css;
    context.fillRect(0, 0, 1, 1);
    return Array.from(context.getImageData(0, 0, 1, 1).data);
  };
  const probe = document.createElement("span");
  document.body.append(probe);
  const token = (name) => {
    probe.style.color = `var(${name})`;
    return pixel(getComputedStyle(probe).color);
  };
  const tokens = {
    surface: token("--attention-surface"),
    amber: token("--warn-weak"),
    page: pixel(getComputedStyle(document.body).backgroundColor),
  };
  probe.remove();
  const holder = document.createElement("div");
  holder.style.cssText = "display:flex;flex-direction:column;gap:8px;padding:16px;align-items:flex-start";
  document.body.append(holder);
  const marks = {
    count: ["a", "pill warn", {}],
    stage: ["span", "stage-badge", { "data-state": "waiting" }],
    status: ["span", "badge s-blocked", {}],
    warn: ["span", "badge b-warn", {}],
    approval: ["div", "approval", {}],
  };
  const seen = {};
  for (const [name, [tag, className, attributes]] of Object.entries(marks)) {
    const node = document.createElement(tag);
    node.className = className;
    node.textContent = "Waiting for you";
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    holder.append(node);
    const style = getComputedStyle(node);
    seen[name] = { ground: pixel(style.backgroundColor), ink: pixel(style.color) };
  }
  holder.remove();
  return { tokens, seen };
}"""


def _luminance(rgb: list[int]) -> float:
    def channel(value: int) -> float:
        c: float = value / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(value) for value in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(one: list[int], other: list[int]) -> float:
    lighter, darker = sorted((_luminance(one), _luminance(other)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def address(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[str]:
    home: Path = tmp_path_factory.mktemp("home")
    (home / "config.toml").write_text(
        f'[browser]\nheadless = true\n\n[models]\nmain = "{SCRIPTED_MODEL}"\n\n[memory]\nembed_enabled = false',
        encoding="utf-8",
    )
    patch: pytest.MonkeyPatch = pytest.MonkeyPatch()
    patch.setenv("DOT_HOME", str(home))
    patch.setenv("DOT_CHROME_DIR", str(tmp_path_factory.mktemp("chrome")))
    runtime: Runtime = await build_runtime(load_config(home / "config.toml"))
    manager: RunManager = RunManager(runtime)
    stopping: asyncio.Event = asyncio.Event()
    listener = bind_listener("127.0.0.1", 0)
    port: int = listener.getsockname()[1]
    context: ServerContext = ServerContext(
        runtime=runtime,
        manager=manager,
        scheduler=None,
        token=TOKEN,
        host="127.0.0.1",
        port=port,
        started_at=time.time(),
        stopping=stopping,
    )
    server: DotServer = DotServer(serving_config(create_app(context)), stopping)
    serving: asyncio.Task[None] = asyncio.create_task(server.serve(sockets=[listener]))
    while not server.started:
        assert not serving.done(), "the server stopped while starting"
        await asyncio.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        stopping.set()
        await serving
        await manager.shutdown()
        await close_runtime(runtime)
        patch.undo()


async def test_the_marks_that_say_a_run_waits_have_no_yellow_ground_in_any_theme(address: str) -> None:
    """Each mark's ground is none, or the theme's attention surface; never the fixed amber of `--warn-weak`; its ink
    reads at 4.5:1 on what stands behind it (the mark's own ground, else the page's)."""
    host, port = "127.0.0.1", int(address.rpartition(":")[2])
    problems: list[str] = []
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch()
        try:
            page: Page = await browser.new_page(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
            await page.goto(ui_url(host, port, TOKEN))
            await page.wait_for_selector(".stage", timeout=15000)
            for scheme in ("light", "dark"):
                for theme in _THEMES:
                    where: str = f"{theme} {scheme}"
                    found = await page.evaluate(_MARKS, [theme, scheme])
                    tokens: dict[str, list[int]] = found["tokens"]
                    for name, mark in found["seen"].items():
                        ground: list[int] = mark["ground"]
                        # The ink is read on what is behind: the mark's own ground when it has one, else the page's.
                        behind: list[int] = tokens["page"] if ground[3] == 0 else ground[:3]
                        if ground[3] != 0 and ground[:3] == tokens["amber"][:3]:
                            problems.append(f"{where}: {name} is on the fixed amber ground {ground}")
                        if ground[3] != 0 and ground[:3] != tokens["surface"][:3]:
                            problems.append(f"{where}: {name} ground {ground} is not the attention surface")
                        ratio: float = _contrast(mark["ink"], behind)
                        if ratio < 4.5:
                            problems.append(f"{where}: {name} ink on its ground {ratio:.2f} < 4.5")
            assert errors == []
            await page.context.close()
        finally:
            await browser.close()
    assert problems == [], problems
