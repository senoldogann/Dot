"""The Ollama on this Mac in the chat's model list while it has no chat model (item 2203): its section stays, says so,
names the configured model it lacks as not on this Mac, and its Pull pulls it with the progress in a dialog, after which
the model is offered. A real server over a throw-away home and a stand-in Ollama on 127.0.0.1; no model is called."""

import asyncio
import time
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from chat_settings import open_settings
from ollama_stand_in import EMBEDDER, OllamaState, ollama_stand_in
from playwright.async_api import Browser, BrowserContext, Locator, Page, async_playwright, expect

from dotagent.agent.manager import RunManager
from dotagent.config import load_config
from dotagent.evals.toolcalls_play import no_keychain
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config
from dotagent.server.links import ui_url

pytestmark = [pytest.mark.asyncio(loop_scope="module")]

TOKEN: str = "ollama-pull-token"
MISSING: str = "gemma4:cloud"
GOAL: str = "textarea[aria-label='Goal']"


@pytest.fixture(scope="module")
def ollama() -> Iterator[tuple[OllamaState, str]]:
    with ollama_stand_in() as served:
        yield served


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory, ollama: tuple[OllamaState, str]) -> AsyncIterator[Runtime]:
    """A runtime in a throw-away home whose Ollama is the stand-in, with a fallback model it lacks."""
    home: Path = tmp_path_factory.mktemp("home")
    (home / "config.toml").write_text(
        "[browser]\nheadless = true\n\n[memory]\nembed_enabled = false\n\n"
        f'[models]\nstandby = ["ollama:{MISSING}"]\n\n[providers.ollama]\nbase_url = "{ollama[1]}"\n',
        encoding="utf-8",
    )
    patch: pytest.MonkeyPatch = pytest.MonkeyPatch()
    patch.setenv("DOT_HOME", str(home))
    patch.setenv("DOT_CHROME_DIR", str(tmp_path_factory.mktemp("chrome")))
    keychain = no_keychain()
    keychain.__enter__()
    built: Runtime = await build_runtime(load_config(home / "config.toml"))
    try:
        yield built
    finally:
        await close_runtime(built)
        keychain.__exit__(None, None, None)
        patch.undo()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def served(runtime: Runtime) -> AsyncIterator[str]:
    """The address of a real server over the runtime."""
    manager: RunManager = RunManager(runtime)
    try:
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
    finally:
        await manager.shutdown()


async def test_the_api_lists_the_ollama_with_no_chat_model_and_refuses_a_name_it_cannot_pull(served: str) -> None:
    async with httpx.AsyncClient(base_url=served, headers={"Authorization": f"Bearer {TOKEN}"}) as http:
        listed: httpx.Response = await http.get("/api/models")
        refused: httpx.Response = await http.post("/api/models/ollama/pull", json={"model": "qwen3 8b; rm"})
    assert listed.status_code == 200, listed.text
    (ollama,) = [one for one in listed.json() if one["provider"] == "ollama"]
    assert ollama["error"] is None and ollama["models"] == [], f"{EMBEDDER} is no chat model"
    assert ollama["pull"] is True and MISSING in ollama["missing"]
    assert refused.status_code in (400, 422), refused.text


@pytest.mark.browser
@pytest.mark.parametrize("phone", [False, True], ids=["desktop", "phone"])
async def test_the_chat_settings_keep_the_ollama_and_pull_the_model_it_lacks(
    runtime: Runtime, served: str, ollama: tuple[OllamaState, str], phone: bool
) -> None:
    state: OllamaState = ollama[0]
    # Each width pulls the model itself: the stand-in forgets the pull of the width before.
    with state.lock:
        state.installed = [one for one in state.installed if one != MISSING]
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
        try:
            context: BrowserContext = await browser.new_context(
                viewport={"width": 390, "height": 844} if phone else {"width": 1280, "height": 860},
                has_touch=phone,
                is_mobile=phone,
                reduced_motion="reduce",
            )
            page: Page = await context.new_page()
            errors: list[str] = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            await page.goto(ui_url("127.0.0.1", int(served.rpartition(":")[2]), TOKEN))
            await expect(page.locator(GOAL)).to_be_visible()
            sheet: Locator = await open_settings(page, page)
            section: Locator = sheet.locator("details.sheet-section[data-provider='ollama']")
            pulled: Locator = section.get_by_role("option").and_(page.locator(f"[title='ollama:{MISSING}']"))
            await expect(section).to_contain_text("No chat model on this Mac's Ollama")
            missing: Locator = section.locator(f".ollama-missing[data-model='{MISSING}']")
            await expect(missing).to_contain_text("Not on this Mac")
            await missing.get_by_role("button", name=f"Pull {MISSING}").click()
            dialog: Locator = page.get_by_role("dialog", name="Pull a model into Ollama")
            await expect(dialog.get_by_role("textbox", name="Model name")).to_have_value(MISSING)
            await dialog.get_by_role("button", name="Pull", exact=True).click()
            await expect(dialog).to_be_hidden()
            assert MISSING in state.installed
            # Pulled, the model is offered in the sheet still open, and no longer named as missing.
            await expect(pulled).to_be_visible()
            await expect(section.locator(f".ollama-missing[data-model='{MISSING}']")).to_have_count(0)
            assert errors == []
        finally:
            await browser.close()
