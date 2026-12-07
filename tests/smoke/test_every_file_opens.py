"""Every file a chat names opens in place (item 2781), on the pages of a daemon in Chrome. The answer names a note, a
voice memo and a clip in the forms an agent writes them (a path in code, a bare name in words, a link's label, a bold
name), a tool row of the work log lists the file it wrote, and the files the owner attached open from their chips: each
click shows the file beside the conversation, a sound and a video in a player whose element has a source, a Markdown
note formatted and as its source. A file of no kind the panel shows says so and offers to show it in the Finder.
No network and no model service is used: the scripted model plays the run, the home folder the daemon shows is a scratch
one, and a stand-in takes the place of Launch Services, so a test never opens an application (and the test runs where
AppKit is not there).
"""

import asyncio
import os
import re
import sys
import time
import wave
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from types import ModuleType

import pytest
import pytest_asyncio
from playwright.async_api import Browser, Locator, Page, async_playwright, expect

import dotagent.desktop
from dotagent.agent.attachments import StoredAttachment, store_attachment
from dotagent.agent.manager import RunManager
from dotagent.config import load_default_config
from dotagent.evals.runner import SCRIPTED_MODEL, eval_config, eval_environment, scratch_home
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.runtime import Runtime, close_runtime, open_runtime
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config
from dotagent.server.links import ui_url
from dotagent.store.models import RunRecord
from dotagent.tools.meta import FINISH_TOOL

pytestmark = pytest.mark.asyncio(loop_scope="module")

TOKEN: str = "every-file-opens-test-token"
WAIT_S: float = 30.0
NOTE: str = "# Plan\n\nPay the **rent** first.\n"
_VIDEO_SAMPLE: Path = Path(__file__).resolve().parents[2] / "ios/Next/UITests/attachment-sample.mp4"
# The answer names each file in a form of its own: a path in code, a bare name in words, a link's label, a bold name, a
# tilde path in a list, and a file of a kind the panel does not show.
ANSWER: str = (
    "Made these:\n\n"
    "- `~/Documents/plan.md`\n"
    "- the memo, `~/Documents/memo.wav`\n"
    "- [the recording](~/Documents/memo.wav)\n"
    "- **clips/intro.mp4**\n\n"
    "Then I wrote notes.txt in words, and the archive is `~/Documents/old.bin`."
)
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider


def _turns(workspace: Path) -> list[ScriptedTurn]:
    """The run writes a note in the workspace, then answers."""
    write: ScriptedTurn = ScriptedTurn(
        text="",
        calls=(
            ScriptedCall(
                tool="write_file", arguments={"path": str(workspace / "made" / "summary.md"), "content": NOTE}
            ),
        ),
    )
    finish: ScriptedTurn = ScriptedTurn(
        text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": ANSWER, "success": True}),)
    )
    return [write, finish] * 2


def _memo(path: Path) -> None:
    """A second of silence as a WAV file."""
    with wave.open(str(path), "wb") as memo:
        memo.setnchannels(1)
        memo.setsampwidth(2)
        memo.setframerate(8000)
        memo.writeframes(bytes(16000))


def _user_home(root: Path) -> Path:
    home: Path = root / "user"
    (home / "Documents").mkdir(parents=True)
    (home / "Documents" / "plan.md").write_text(NOTE, encoding="utf-8")
    _memo(home / "Documents" / "memo.wav")
    (home / "Documents" / "old.bin").write_bytes(b"\x00\x01\x02\x03")
    return home


def _stock(workspace: Path, user_home: Path) -> tuple[StoredAttachment, ...]:
    """The workspace's clip and notes, and the voice memo and the clip the owner attaches."""
    (workspace / "clips").mkdir()
    (workspace / "clips" / "intro.mp4").write_bytes(_VIDEO_SAMPLE.read_bytes())
    (workspace / "notes.txt").write_text("Notes.\n", encoding="utf-8")
    return (
        store_attachment(workspace, "voice.wav", "audio/wav", (user_home / "Documents" / "memo.wav").read_bytes()),
        store_attachment(workspace, "clip.mp4", "video/mp4", _VIDEO_SAMPLE.read_bytes()),
    )


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def login_env() -> dict[str, str]:
    # The test's own environment stands for the login shell's, which a machine without Zsh cannot read.
    return dict(os.environ)


@asynccontextmanager
async def _daemon(
    login_env: dict[str, str], user_home: Path, turns: Callable[[Path], list[ScriptedTurn]]
) -> AsyncIterator[tuple[Runtime, RunManager, str]]:
    runtime: Runtime = await open_runtime(eval_config(load_default_config()), login_env)
    try:
        await runtime.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, turns(runtime.workspace)))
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
        with pytest.MonkeyPatch.context() as patch:
            patch.setenv("HOME", str(user_home))
            server: DotServer = DotServer(serving_config(create_app(context)), stopping)
        serving: asyncio.Task[None] = asyncio.create_task(server.serve(sockets=[listener]))
        while not server.started:
            assert not serving.done(), "the server stopped while starting"
            await asyncio.sleep(0.05)
        try:
            yield runtime, manager, f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            stopping.set()
            await serving
            await manager.shutdown()
    finally:
        await close_runtime(runtime)


_DURATION: str = (
    "(player) => player.readyState >= 1 ? player.duration : new Promise((done, failed) => {"
    " player.addEventListener('loadedmetadata', () => done(player.duration), { once: true });"
    " player.addEventListener('error', () => failed(new Error(String(player.error?.message))), { once: true }); })"
)


async def _close(page: Page, view: Locator) -> None:
    await view.get_by_role("button", name="Close the file").click()
    await expect(view).to_have_count(0)


@pytest.mark.browser
async def test_every_file_a_chat_names_or_carries_opens_in_place(
    login_env: dict[str, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Item 2781: a name in bold, a link's label, a file a step wrote and a voice memo or clip the owner attached were
    text; each opens now, and a file the panel cannot show offers the Finder."""
    loop: asyncio.AbstractEventLoop = asyncio.get_running_loop()
    revealed: asyncio.Queue[Path] = asyncio.Queue()
    stand_in = ModuleType("dotagent.desktop.apps")
    stand_in.__dict__["open_document"] = lambda _path: None
    # The daemon calls it from a thread: the page's loop hears of it.
    stand_in.__dict__["reveal_document"] = lambda path: loop.call_soon_threadsafe(revealed.put_nowait, path)
    monkeypatch.setitem(sys.modules, stand_in.__name__, stand_in)
    monkeypatch.setattr(dotagent.desktop, "apps", stand_in, raising=False)
    with scratch_home() as home, eval_environment(home, {}):
        user_home: Path = _user_home(home)
        async with (
            _daemon(login_env, user_home, _turns) as (runtime, manager, address),
            async_playwright() as playwright,
        ):
            files: tuple[StoredAttachment, ...] = await asyncio.to_thread(_stock, runtime.workspace, user_home)
            browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
            try:
                for width in (1280, 390):
                    await _one_size(browser, manager, address, files, width, tmp_path, revealed)
            finally:
                await browser.close()


async def _one_size(
    browser: Browser,
    manager: RunManager,
    address: str,
    files: tuple[StoredAttachment, ...],
    width: int,
    shots: Path,
    revealed: asyncio.Queue[Path],
) -> None:
    page: Page = await browser.new_page(viewport={"width": width, "height": 900}, reduced_motion="reduce")
    await page.goto(ui_url("127.0.0.1", int(address.rpartition(":")[2]), TOKEN))
    run: RunRecord = await manager.start(
        f"Look at the files ({width}) and see #~/Documents/plan.md",
        "task",
        SCRIPTED_MODEL,
        None,
        "test",
        None,
        None,
        "standard",
        None,
        "ask",
        False,
        files,
    )
    async with asyncio.timeout(WAIT_S):
        assert (await manager.wait(run.id)).status == "done"
    await page.goto(f"{address}/#/runs/{run.id}")
    await expect(page.locator(".answer")).to_contain_text("the archive is")
    view: Locator = page.locator(".file-view")
    answer: Locator = page.locator(".answer")

    # A note named in code opens formatted, and its source is a click away, with a switch that wraps its lines.
    await answer.locator("button.code-path").filter(has_text="plan.md").click()
    await expect(view.get_by_role("heading", name="Plan")).to_be_visible()
    await view.get_by_role("button", name="Source").click()
    await expect(view.locator(".code-view")).to_be_visible()
    wrap: Locator = view.locator(".file-wrap")
    await wrap.click()
    await expect(view.locator(".code-view")).to_have_attribute("data-wrap", "on")
    await _close(page, view)

    # A name in a link's label, a name in bold and a name in words each open their file.
    await answer.get_by_text("the recording").click()
    await expect(view).to_have_attribute("data-kind", "audio")
    await expect(view.locator("audio.file-audio")).to_have_attribute("src", re.compile(r"^blob:"))
    await _close(page, view)
    await answer.locator("button.file-word", has_text="intro.mp4").click()
    await expect(view).to_have_attribute("data-kind", "video")
    video: Locator = view.locator("video.file-video")
    await expect(video).to_have_attribute("src", re.compile(r"^blob:"))
    assert await video.evaluate(_DURATION) > 0
    await page.screenshot(path=str(shots / f"video-{width}.png"))
    await _close(page, view)
    await answer.locator("button.file-word", has_text="notes.txt").click()
    await expect(view).to_have_attribute("data-kind", "text")
    await _close(page, view)

    # The step that wrote a file lists it under its row, once the steps are shown.
    await page.get_by_role("button", name="Show steps").first.click()
    step: Locator = page.locator(".step-file", has_text="summary.md")
    await step.click()
    await expect(view.get_by_role("heading", name="Plan")).to_be_visible()
    await _close(page, view)

    # A file the panel does not show says so and offers the Finder.
    await answer.locator("button.code-path").filter(has_text="old.bin").click()
    await expect(view).to_have_attribute("data-kind", "other")
    await view.get_by_role("button", name="Show in Finder").click()
    async with asyncio.timeout(WAIT_S):
        assert (await revealed.get()).name == "old.bin"
    await _close(page, view)

    # The files the owner attached play from their chips.
    chips: Locator = page.locator("button.attach-chip")
    await chips.filter(has_text="voice.wav").click()
    await expect(view).to_have_attribute("data-kind", "audio")
    await expect(view.locator("audio.file-audio")).to_have_attribute("src", re.compile(r"^blob:"))
    await _close(page, view)
    # A video is a tile of its first frame, which plays it full screen over the page.
    await page.locator("button.sent-video").click()
    player: Locator = page.locator("video.player-video")
    await expect(player).to_have_attribute("src", re.compile(r"^blob:"))
    await page.keyboard.press("Escape")
    await expect(player).to_have_count(0)

    # The file the owner tagged with # in the message opens from the message.
    await page.locator(".user-message button.file-word, .user-message button.code-path").first.click()
    await expect(view.get_by_role("heading", name="Plan")).to_be_visible()
    await _close(page, view)
    await page.close()
