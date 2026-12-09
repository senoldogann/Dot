"""The work told in one line (item 663). With Settings › Interface › Work in a chat on "What it is doing", a run's steps
and thoughts are out of the conversation, and one line under it says what the run does now, in the words of its
latest event ("Working…" while a command runs without its own summary); pressed, it shows the steps again, and once
the run is over it offers them. With the default, every step shows and the line does not. Measured in Chrome on a real
run of a scripted model whose command takes a few seconds."""

# Test-change: The phone uses Hide steps and shows single calls directly in a visible work log.
# Test-change: The line says its words as Dot Next's does (item 2662): a state that waits on the owner or on a stop is
# still, without the trailing "…"; the face stands in every state; a finished run keeps the line as its fold ("Worked
# for 2s"); and a step that waits on something is one quiet line of its own.

import asyncio
import re
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import pytest
from playwright.async_api import Browser, Locator, Page, async_playwright, expect

from dotagent.agent.manager import RunManager
from dotagent.config import load_config
from dotagent.core.paths import ensure_layout
from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config
from dotagent.server.links import ui_url
from dotagent.store.models import RunRecord
from dotagent.tools.meta import FINISH_TOOL

pytestmark = [pytest.mark.browser, pytest.mark.asyncio]

TOKEN: str = "work-status-token"
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_TURNS: tuple[ScriptedTurn, ...] = (
    ScriptedTurn(text="Listing it now.", calls=(ScriptedCall(tool="shell", arguments={"command": "sleep 6"}),)),
    ScriptedTurn(text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "Done.", "success": True}),)),
)
# What the step said it does next, which the line says while its command runs (item 1131).
_TOLD_WORDS: str = r"^Listing it now…$"


@pytest.fixture
def own_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home: Path = tmp_path / "home"
    monkeypatch.setenv("DOT_HOME", str(home))
    monkeypatch.setenv("DOT_CHROME_DIR", str(tmp_path / "chrome"))
    ensure_layout()
    return home


@asynccontextmanager
async def _served(home: Path, turns: tuple[ScriptedTurn, ...]) -> AsyncIterator[tuple[RunManager, str, int]]:
    """A daemon whose scripted model takes ``turns`` (a command of a few seconds, and the answer): its run manager,
    address and port."""
    (home / "config.toml").write_text(
        f'[browser]\nheadless = true\n\n[models]\nmain = "{SCRIPTED_MODEL}"\n\n[agent]\ngoal_mode = false',
        encoding="utf-8",
    )
    runtime: Runtime = await build_runtime(load_config(home / "config.toml"))
    await runtime.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, list(turns)))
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
            yield manager, f"http://127.0.0.1:{port}", port
        finally:
            server.should_exit = True
            stopping.set()
            await serving
    finally:
        await manager.shutdown()
        await close_runtime(runtime)


async def _start(manager: RunManager) -> RunRecord:
    return await manager.start(
        "List the folder slowly",
        "task",
        SCRIPTED_MODEL,
        None,
        "test",
        None,
        None,
        "standard",
        None,
        "yolo",
        False,
        (),
    )


async def _open(
    browser: Browser, port: int, address: str, run_id: str, work: str | None, width: int, *, time: bool = False
) -> Page:
    # A desktop's 1440x900 or a phone's 390x844 (the owner's rule of 2026-11-27: phone and desktop move together).
    height: int = 844 if width < 600 else 900
    page: Page = await browser.new_page(viewport={"width": width, "height": height}, reduced_motion="reduce")
    await page.add_init_script("sessionStorage.setItem('dot.opened', '1')")
    if work is not None:
        await page.add_init_script(f"localStorage.setItem('dot.work', '{work}')")
    if time:
        # Settings › General › Chat › Show working time: off until asked, so a finished run's line is gone.
        await page.add_init_script("localStorage.setItem('dot.workTime', 'shown')")
    await page.goto(ui_url("127.0.0.1", port, TOKEN))
    await page.goto(f"{address}/#/runs/{run_id}")
    return page


async def test_the_line_says_what_the_run_does_and_hides_the_steps_until_asked(own_home: Path, tmp_path: Path) -> None:
    async with _served(own_home, _TURNS) as (manager, address, port):
        run: RunRecord = await _start(manager)
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(headless=True)
            try:
                page: Page = await _open(browser, port, address, run.id, "status", 1280, time=True)
                line = page.locator(".work-status")
                words = line.locator(".work-status-words")
                await expect(line).to_have_attribute("data-state", "working")
                await expect(words).to_have_text(re.compile(_TOLD_WORDS))
                # The message it said on the way folds with the steps (item 1131).
                await expect(page.locator(".bubble.say.say-progress")).to_be_hidden()
                # The face in every state, never three dots in its place (item 2662, as the phone's line draws it).
                await expect(line.locator(".typing-dots")).to_have_count(0)
                # The agent typing (item 843): its face first, in the answer's face's place, the words where the words
                # of the messages start, 28 px of face and a gap of 8 on.
                await expect(line.locator(".turn-face .avatar")).to_have_count(1)
                face_x, words_x = await line.evaluate(
                    "(line) => { const box = (part) => line.querySelector(part).getBoundingClientRect();"
                    " return [box('.turn-face').x, box('.work-status-words').x]; }"
                )
                assert words_x - face_x == 36, (face_x, words_x)
                # Its words alone while the run works (item 971, the owner's ask): no dots, and no "Show steps"
                # beside them; the line itself is the way to the steps, as its tooltip says, and its name to a screen
                # reader too (item 977).
                await expect(line.locator(".work-status-dots")).to_have_count(0)
                await expect(line).to_have_attribute("title", "Show steps")
                await expect(line).to_have_accessible_name(re.compile(r"Show steps$"))
                more_box = await line.locator(".work-status-more").bounding_box()
                assert more_box is not None and more_box["width"] <= 1 and more_box["height"] <= 1, more_box
                face = await line.locator(".turn-face").bounding_box()
                assert face is not None
                await page.mouse.click(face["x"] + face["width"] / 2, face["y"] + face["height"] / 2)
                await expect(line).to_have_attribute("aria-expanded", "true")
                await line.click()
                await expect(line).to_have_attribute("aria-expanded", "false")
                await expect(page.locator(".step-run")).to_be_hidden()
                await page.screenshot(path=str(tmp_path / "working.png"))
                # Pressed while the run works, the line shows the steps; pressed again, it folds them back; pressed a
                # third time, the steps stay shown when the answer comes.
                await line.click()
                await expect(page.locator(".step-run").first).to_be_visible()
                await expect(line).to_have_attribute("aria-expanded", "true")
                # The steps draw the command at work and what the run said: the line says neither a second time, it only
                # folds them back (item 2240: two "Thinking" lines, one under the other).
                await expect(words).to_have_text("Hide steps")
                await expect(line).to_have_attribute("data-kind", "steps")
                await line.click()
                await expect(page.locator(".step-run")).to_be_hidden()
                await expect(words).to_have_text(re.compile(_TOLD_WORDS))
                await line.click()
                async with asyncio.timeout(30):
                    assert (await manager.wait(run.id)).status == "done"
                await expect(line).to_have_attribute("data-state", "over")
                await expect(page.locator(".answer .prose")).to_have_text("Done.")
                # Over, the line is the fold of the work, as the phone draws a finished run's (items 2662 and 1904):
                # how long it took, and nothing after it.
                await expect(line.locator(".work-status-words")).to_have_text(re.compile(r"^Worked for \d+s$"))
                await expect(line).to_have_attribute("data-fold", "")
                # The foot's button starts from that: the steps are shown, and it folds them (the review of item 842).
                await expect(page.locator(".answer-steps")).to_have_text("Hide steps")
                await expect(page.locator(".answer-steps")).to_have_attribute("aria-pressed", "true")
                await page.locator(".answer").hover()
                await page.locator(".answer-steps").click()
                await expect(page.locator(".step-run")).to_be_hidden()
                # Over, the steps are in the answer's foot too (item 842), and the line stays the fold of the work,
                # folded with them: one press, wherever it is given, shows them again.
                await expect(line).to_be_visible()
                await expect(line).to_have_attribute("aria-expanded", "false")
                steps: Locator = page.locator(".answer .answer-foot").get_by_role("button", name="Show steps")
                await page.locator(".answer").hover()
                await steps.click()
                await expect(page.locator(".step-run").first).to_be_visible()
                await expect(page.locator(".answer-steps")).to_have_text("Hide steps")
                await expect(page.locator(".answer-steps")).to_have_attribute("aria-pressed", "true")
                await page.locator(".answer-steps").click()
                await expect(page.locator(".step-run")).to_be_hidden()
                await page.close()
                # On a phone's width the button is in the foot, which a touch screen always shows, and the steps fold
                # out of the conversation as wide.
                phone: Page = await _open(browser, port, address, run.id, "status", 390, time=True)
                await expect(phone.locator(".answer-steps")).to_have_text("Show steps")
                # Dot's words stand in a bubble on both surfaces (item 2997; plain from item 2918 to it, a bubble
                # before: item 2122). What the run said on the way is a quiet note with no fill (item 1182) and
                # folds with the steps, a note among them (item 1131).
                fills: list[str] = await phone.locator(".run-thread .answer > .prose").evaluate_all(
                    "nodes => nodes.map((node) => getComputedStyle(node).backgroundColor)"
                )
                assert len(fills) == 1 and fills[0] != "rgba(0, 0, 0, 0)", fills
                await expect(phone.locator(".bubble.say.say-progress")).to_be_hidden()
                # A step whose model has sent only spaces holds no empty bubble: timeline.js marks it blank, and the
                # rule that hides it is one the browser keeps (a `:has()` inside a `:has()` was dropped whole).
                blank: str = await phone.locator(".run-thread").first.evaluate(
                    "thread => { const node = document.createElement('div');"
                    " node.className = 'bubble say live'; node.toggleAttribute('data-blank', true);"
                    " node.append(Object.assign(document.createElement('div'), { className: 'prose stream' }));"
                    " thread.append(node); const shown = getComputedStyle(node).display; node.remove(); return shown; }"
                )
                assert blank == "none", blank
                await expect(phone.locator(".work-status")).to_be_visible()
                await expect(phone.locator(".work-status-words")).to_have_text(re.compile(r"^Worked for \d+s$"))
                await expect(phone.locator(".step-run")).to_be_hidden()
                await phone.screenshot(path=str(tmp_path / "phone.png"))
                await phone.close()
            finally:
                await browser.close()


async def test_by_default_the_steps_fold_away_and_the_line_offers_them(own_home: Path) -> None:
    """Item 830: until the owner chooses, a chat shows the conversation as people chat, the steps a press away. Item
    2859: a finished run's "Worked for" line is not there until Settings › General › Chat › Show working time is on; the
    steps stay a press away in the answer's foot."""
    async with _served(own_home, _TURNS) as (manager, address, port):
        run: RunRecord = await _start(manager)
        async with asyncio.timeout(30):
            assert (await manager.wait(run.id)).status == "done"
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(headless=True)
            try:
                page: Page = await _open(browser, port, address, run.id, None, 1280)
                await expect(page.locator(".answer .prose")).to_have_text("Done.")
                await expect(page.locator(".step-run").first).to_be_hidden()
                await expect(page.locator(".answer-steps")).to_have_count(1)
                # No "Worked for" line under the answer until the setting is on; the steps are in the answer's foot.
                await expect(page.locator(".work-status")).to_be_hidden()
                await expect(page.get_by_text(re.compile(r"^Worked for"))).to_have_count(0)
                await page.close()
                # With the setting on the line is the fold of the finished run, as on the phone (item 2662).
                timed: Page = await _open(browser, port, address, run.id, None, 1280, time=True)
                await expect(timed.locator(".answer .prose")).to_have_text("Done.")
                await expect(timed.locator(".work-status")).to_be_visible()
                await expect(timed.locator(".work-status-words")).to_have_text(re.compile(r"^Worked for \d+s$"))
                await timed.close()
            finally:
                await browser.close()


async def test_the_line_says_the_run_waits_for_you_only_until_the_step_is_answered(own_home: Path) -> None:
    """Item 1148: while a step waits for the owner's yes the line says so; once it is answered the line says the work
    it was at again, while its command still runs (the pre-push review: it kept "Waiting for you" until the command
    ended)."""
    async with _served(own_home, _TURNS) as (manager, address, port):
        # A rule has the command ask, as a rule of the owner's would.
        async with httpx.AsyncClient(base_url=address, headers={"Authorization": f"Bearer {TOKEN}"}) as api:
            asked = await api.post(
                "/api/rules",
                json={"behavior": "ask", "tool_glob": "shell", "match_regex": "sleep", "description": "Ask"},
            )
            assert asked.status_code == 201, asked.text
        run: RunRecord = await manager.start(
            "List the folder slowly",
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
            (),
        )
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(headless=True)
            try:
                page: Page = await _open(browser, port, address, run.id, "status", 1280)
                words: Locator = page.locator(".work-status .work-status-words")
                await expect(words).to_have_text("Waiting for you", timeout=15_000)
                # Said once to a screen reader, as a change of state.
                await expect(
                    page.locator(".run-thread [role='status']").filter(has_text="Waiting for you")
                ).to_have_count(1)
                await page.get_by_label("Dot asked you").get_by_role("button", name="Allow", exact=True).first.click()
                await expect(words).to_have_text(re.compile(_TOLD_WORDS))
                async with asyncio.timeout(30):
                    assert (await manager.wait(run.id)).status == "done"
            finally:
                await browser.close()


@pytest.mark.parametrize("width", [1280, 390])
async def test_the_line_says_a_desktop_step_waits_for_you_to_step_away(own_home: Path, width: int) -> None:
    """Item 2222: a desktop step that waits for the owner to step away from the Mac (item 1890) is said so, not "Working
    on the Mac", which read as a step that hung; once the wait ends the line says the step's words again. The two
    events of the wait are sent to the run's bus as ``desktop_act`` sends them, while its command runs (long enough
    for both)."""
    turns: tuple[ScriptedTurn, ...] = (
        ScriptedTurn(text="Listing it now.", calls=(ScriptedCall(tool="shell", arguments={"command": "sleep 20"}),)),
        _TURNS[1],
    )
    async with _served(own_home, turns) as (manager, address, port):
        run: RunRecord = await _start(manager)
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(headless=True)
            try:
                page: Page = await _open(browser, port, address, run.id, "status", width)
                words: Locator = page.locator(".work-status .work-status-words")
                await expect(words).to_have_text(re.compile(_TOLD_WORDS))
                bus = manager._runtime.bus
                waiting = {"step": 1, "came_back": False, "away_after_s": 600, "until": time.time() + 120}
                await bus.emit(run.id, "desktop_waiting_away", waiting, True)
                await expect(words).to_have_text("Waiting for you to step away from the Mac")
                # A state of its own, said once to a screen reader, as "Waiting for you" is.
                await expect(
                    page.locator(".run-thread [role='status']").filter(has_text="Waiting for you to step away")
                ).to_have_count(1)
                await bus.emit(run.id, "desktop_away", {"step": 1, "end": "away", "waited_s": 3.0}, True)
                await expect(words).to_have_text(re.compile(_TOLD_WORDS))
                async with asyncio.timeout(30):
                    assert (await manager.wait(run.id)).status == "done"
            finally:
                await browser.close()


@pytest.mark.parametrize("width", [1280, 390])
async def test_a_desktop_batch_that_waits_for_you_to_step_away_says_so_on_its_row(own_home: Path, width: int) -> None:
    """Item 2659, the owner's screenshot of 2026-12-05: a desktop batch spun for two minutes as a bare "Desktop act"
    while its activate waited for them to leave the Mac. Its row says the wait under it, and the head of its group
    names the wait, until ``desktop_away``. The batch's call and the wait's events are sent to the run's bus as
    ``desktop_act`` sends them, while the run's command runs."""
    turns: tuple[ScriptedTurn, ...] = (
        ScriptedTurn(text="Listing it now.", calls=(ScriptedCall(tool="shell", arguments={"command": "sleep 20"}),)),
        _TURNS[1],
    )
    async with _served(own_home, turns) as (manager, address, port):
        run: RunRecord = await _start(manager)
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(headless=True)
            try:
                page: Page = await browser.new_page(viewport={"width": width, "height": 844 if width < 600 else 900})
                await page.add_init_script(
                    "sessionStorage.setItem('dot.opened', '1'); localStorage.setItem('dot.work', 'steps');"
                    " localStorage.setItem('dot.foldSteps', 'off')"
                )
                await page.goto(ui_url("127.0.0.1", port, TOKEN))
                await page.goto(f"{address}/#/runs/{run.id}")
                await expect(page.locator(".tool-head[title='shell']")).to_be_visible()
                bus = manager._runtime.bus
                steps = [{"action": "wait", "seconds": 10}, {"action": "activate", "text": "Relay Chat"}]
                call = {"call_id": "desk_1", "tool": "desktop_act", "args": {"app": "Relay Chat", "steps": steps}}
                await bus.emit(run.id, "tool_call", {**call, "timeout_s": 120.0}, True)
                row: Locator = page.locator(".stack.tight").filter(has=page.locator(".tool-head[title='desktop_act']"))
                await expect(row).to_have_count(1)
                why: Locator = row.locator(".tool-wait")
                await expect(why).to_be_hidden()
                waiting = {"step": 2, "came_back": False, "away_after_s": 600, "until": time.time() + 120}
                await bus.emit(run.id, "desktop_waiting_away", waiting, True)
                await expect(why).to_have_text("Waiting until you leave the Mac (up to 2 min)")
                await bus.emit(run.id, "desktop_away", {"step": 2, "end": "limit", "waited_s": 120.0}, True)
                await expect(why).to_be_hidden()
                async with asyncio.timeout(60):
                    assert (await manager.wait(run.id)).status == "done"
            finally:
                await browser.close()


async def test_an_update_streams_under_the_line_and_a_message_steps_it_aside(own_home: Path) -> None:
    """Items 1162 and 1166: words that are an update (their delta says ``says`` "update") stream folded with the
    steps, and the line keeps saying the work while they come; words that may be the answer ("either") and a chat's
    message stream in sight and step the line aside, as they then say what goes on; a live "either" note stays in
    sight under "What it is doing" until its step ends (run.css)."""
    async with _served(own_home, _TURNS) as (_manager, _address, port), async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(headless=True)
        try:
            page: Page = await browser.new_page()
            await page.goto(ui_url("127.0.0.1", port, TOKEN))
            states: list[str] = await page.evaluate(
                """async () => {
                  const { createWorkStatus } = await import("/js/workstatus.js");
                  const line = createWorkStatus({
                    rootRunId: "r1", active: true, queued: false, onToggle: () => undefined, face: null,
                  });
                  const words = (says) => ({
                    run_id: "r1", kind: "delta", data: { kind: "text", text: "Checking it", step: 1, says },
                  });
                  const states = [];
                  for (const says of ["update", "either", "message"]) {
                    line.push({ run_id: "r1", kind: "model_call", data: {} });
                    line.push(words(says));
                    states.push(line.element.dataset.state);
                  }
                  return states;
                }"""
            )
            # Words that may be the answer stream in sight (item 1166), and step the line aside as a message's do.
            assert states == ["working", "quiet", "quiet"], states
            # In sight while they stream: a live update that may be the answer shows under "What it is doing", one
            # that cannot does not, and neither once its step has ended (run.css).
            await page.goto(ui_url("127.0.0.1", port, TOKEN))
            shown: list[str] = await page.evaluate(
                """() => {
                  document.documentElement.dataset.work = "status";
                  const thread = Object.assign(document.createElement("div"), { className: "run-thread" });
                  document.body.append(thread);
                  const line = (classes, either) => {
                    const node = Object.assign(document.createElement("div"), { className: classes });
                    node.toggleAttribute("data-either", either);
                    node.append(Object.assign(document.createElement("div"), { textContent: "Hi" }));
                    thread.append(node);
                    return getComputedStyle(node).display;
                  };
                  return [
                    line("bubble live say say-progress", true),
                    line("bubble live say say-progress", false),
                    line("bubble say say-progress", false),
                  ];
                }"""
            )
            assert shown[0] != "none" and shown[1:] == ["none", "none"], shown
        finally:
            await browser.close()


async def test_a_waiting_step_is_one_quiet_line_and_the_work_line_stands_aside(own_home: Path) -> None:
    """Item 1909 as Dot Next draws it (item 2662): a step that waits on something is one quiet line in the work line's
    place, the terminal's mark and "Waiting · <on what>" and Details; the step's own result ends the wait, and the work
    line says the work again."""
    async with _served(own_home, _TURNS) as (_manager, _address, port), async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(headless=True)
        try:
            page: Page = await browser.new_page()
            await page.goto(ui_url("127.0.0.1", port, TOKEN))
            await page.evaluate("() => { document.documentElement.dataset.work = 'status'; }")
            state: dict[str, object] = await page.evaluate(
                """async () => {
                  const { createWorkStatus } = await import("/js/workstatus.js");
                  let details = 0;
                  const line = createWorkStatus({
                    rootRunId: "r1", active: true, queued: false, onToggle: () => undefined, face: null,
                    onDetails: () => { details += 1; },
                  });
                  document.body.append(line.element, line.waiting);
                  line.push({
                    run_id: "r1", kind: "tool_call", ts: 1, data: { tool: "shell", args: { command: "sleep 6" } },
                  });
                  const before = line.waiting.hasAttribute("data-shown");
                  line.push({
                    run_id: "r1", kind: "tool_call", ts: 2,
                    data: { tool: "wait_until", args: { command: "gh pr view 554" } },
                  });
                  const shown = line.waiting.hasAttribute("data-shown");
                  const words = line.waiting.querySelector(".work-waiting-words").textContent;
                  const awaited = line.element.hasAttribute("data-waiting");
                  line.waiting.querySelector("button").click();
                  line.push({ run_id: "r1", kind: "tool_result", ts: 3, data: { tool: "wait_until" } });
                  return {
                    before, shown, words, awaited, details,
                    after: line.waiting.hasAttribute("data-shown"),
                    back: !line.element.hasAttribute("data-waiting"),
                  };
                }"""
            )
            assert state == {
                "before": False,
                "shown": True,
                "words": "Waiting · gh pr view 554",
                "awaited": True,
                "details": 1,
                "after": False,
                "back": True,
            }, state
        finally:
            await browser.close()


# A run that works without a word on the way (item 1976): it lists a folder, runs a command of a few seconds, answers.
_SILENT_TURNS: tuple[ScriptedTurn, ...] = (
    ScriptedTurn(text="", calls=(ScriptedCall(tool="list_dir", arguments={"path": "."}),)),
    # Long enough for the page to open on a loaded Mac while the run still works (a run of 6 s ended first, 2026-11-27).
    ScriptedTurn(text="", calls=(ScriptedCall(tool="shell", arguments={"command": "sleep 20"}),)),
    ScriptedTurn(text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "Done.", "success": True}),)),
)


async def test_messages_only_tells_the_calls_as_dots_messages_and_the_line_says_how_long(
    own_home: Path, tmp_path: Path
) -> None:
    """Item 1976 and the owner's word of 2026-11-27: with "Messages only" a call is no message of its own; the one live
    line says that it is working and how long it has worked; with "What it is doing" no time
    shows."""
    async with _served(own_home, _SILENT_TURNS) as (manager, address, port):
        run: RunRecord = await _start(manager)
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(headless=True)
            try:
                page: Page = await _open(browser, port, address, run.id, "messages", 390)
                await expect(page.locator(".step-run")).to_be_hidden()
                line: Locator = page.locator(".work-status")
                await expect(line).to_have_attribute("data-state", "working")
                await expect(line).to_have_attribute("data-kind", "command")
                await expect(line.locator(".work-status-words")).to_have_text("Working…")
                await expect(page.locator(".say-narration")).to_have_count(0)
                await expect(line.locator(".work-status-time")).to_have_text(re.compile(r"^· \d+ s$"))
                await page.screenshot(path=str(tmp_path / "messages.png"))
                other: Page = await _open(browser, port, address, run.id, "status", 390)
                await expect(other.locator(".work-status")).to_have_attribute("data-state", "working")
                await expect(other.locator(".work-status-time")).to_be_hidden()
                await expect(other.locator(".work-status")).to_have_attribute("data-kind", "command")
                await expect(other.locator(".work-status-words")).to_have_text("Working…")
                await other.locator(".work-status").click()
                await expect(other.locator(".step-run", has_text="sleep 20").first).to_be_visible()
                async with asyncio.timeout(60):
                    assert (await manager.wait(run.id)).status == "done"
                # Over, the answer stands, no line of a call beside it, and the steps are one press away.
                await expect(page.locator(".answer .prose")).to_have_text("Done.")
                await expect(page.locator(".say-narration")).to_have_count(0)
                await page.close()
                await other.close()
            finally:
                await browser.close()


@pytest.mark.parametrize("width", [1440, 390])
async def test_with_messages_only_the_line_says_the_call_not_the_message_above_it(
    own_home: Path, tmp_path: Path, width: int
) -> None:
    """Item 2472, after Grok Bot's line under its message: with "Messages only" what the run said on the way stands as
    its message right above the line, which says it is working rather than repeating those words or showing the command;
    with "What it is doing" the message folds away and the line says it (item 1131)."""
    async with _served(own_home, _TURNS) as (manager, address, port):
        async with httpx.AsyncClient(base_url=address, headers={"Authorization": f"Bearer {TOKEN}"}) as api:
            asked = await api.post(
                "/api/rules",
                json={"behavior": "ask", "tool_glob": "shell", "match_regex": "sleep", "description": "Ask"},
            )
            assert asked.status_code == 201, asked.text
        run: RunRecord = await manager.start(
            "List the folder slowly",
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
            (),
        )
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(headless=True)
            try:
                page: Page = await _open(browser, port, address, run.id, "messages", width)
                other: Page = await _open(browser, port, address, run.id, "status", width)
                line: Locator = page.locator(".work-status")
                await expect(line).to_have_attribute("data-state", "working")
                await expect(line.locator(".work-status-words")).to_have_text("Waiting for you")
                await expect(other.locator(".work-status-words")).to_have_text("Waiting for you")
                allow: Locator = (
                    page.get_by_label("Dot asked you").get_by_role("button", name="Allow", exact=True).first
                )
                await expect(allow).to_be_visible()
                await allow.click()
                await expect(page.locator(".bubble.say.say-progress")).to_have_text("Listing it now.")
                await expect(line.locator(".work-status-words")).to_have_text("Working…")
                await expect(line.locator(".turn-face .avatar")).to_have_count(1)
                await page.screenshot(path=str(tmp_path / f"line-under-message-{width}.png"))
                await expect(other.locator(".work-status-words")).to_have_text(re.compile(_TOLD_WORDS))
                async with asyncio.timeout(60):
                    assert (await manager.wait(run.id)).status == "done"
                await page.close()
                await other.close()
            finally:
                await browser.close()


# A ``model_call`` of the fast model's words (item 2555) as the runtime records it on the run.
_SIDE_CALL: dict[str, object] = {
    "purpose": "work_words",
    "model": "scripted:fast",
    "seconds": 0.4,
    "first_token_seconds": 0.2,
    "input_tokens": 120,
    "output_tokens": 8,
    "cached_tokens": 0,
    "cache_write_tokens": 0,
    "error": None,
}


async def test_a_side_call_and_the_fast_models_words_leave_a_wait_for_you_said(own_home: Path) -> None:
    """Item 2556's pre-push review: the fast model's call is recorded as a ``model_call`` of the run at every change of
    step, and the line took every ``model_call`` for its model typing, which dropped "Waiting for you" while the step
    still waited on the owner. Neither that call nor the words it wrote change a wait; once it is answered the words
    stand."""
    async with _served(own_home, _TURNS) as (manager, address, port):
        async with httpx.AsyncClient(base_url=address, headers={"Authorization": f"Bearer {TOKEN}"}) as api:
            asked = await api.post(
                "/api/rules",
                json={"behavior": "ask", "tool_glob": "shell", "match_regex": "sleep", "description": "Ask"},
            )
            assert asked.status_code == 201, asked.text
        run: RunRecord = await manager.start(
            "List the folder slowly",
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
            (),
        )
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(headless=True)
            try:
                page: Page = await _open(browser, port, address, run.id, "status", 1280)
                words: Locator = page.locator(".work-status .work-status-words")
                await expect(words).to_have_text("Waiting for you", timeout=15_000)
                bus = manager._runtime.bus
                await bus.emit(run.id, "model_call", _SIDE_CALL, True)
                await bus.emit(run.id, "work_words", {"text": "Klasörü listeliyor", "model": "scripted:fast"}, True)
                # A bubble every way of showing the work draws, told after them: once it shows, the page read both.
                await bus.emit(run.id, "first_words", {"text": "Bakıyorum.", "model": "scripted:fast"}, True)
                await expect(page.locator(".say-first")).to_have_text("Bakıyorum.")
                await expect(words).to_have_text("Waiting for you")
                await page.get_by_label("Dot asked you").get_by_role("button", name="Allow", exact=True).first.click()
                await expect(words).to_have_text("Klasörü listeliyor…")
                async with asyncio.timeout(30):
                    assert (await manager.wait(run.id)).status == "done"
            finally:
                await browser.close()


@pytest.mark.parametrize("width", [1440, 390])
async def test_the_fast_models_words_say_the_work_in_place_of_the_steps_own(own_home: Path, width: int) -> None:
    """Item 2556: a ``work_words`` event (the fast model's few words of what the run is doing, item 2555) stands in
    place of the step's own words, with "Messages only" and with "What it is doing", and in a page opened later from
    the stored events; a wait of the owner's is said over them, and once it ends the words come back. The event is sent
    to the run's bus as the daemon sends it, while its command runs."""
    turns: tuple[ScriptedTurn, ...] = (
        ScriptedTurn(text="Listing it now.", calls=(ScriptedCall(tool="shell", arguments={"command": "sleep 20"}),)),
        _TURNS[1],
    )
    async with _served(own_home, turns) as (manager, address, port):
        run: RunRecord = await _start(manager)
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(headless=True)
            try:
                page: Page = await _open(browser, port, address, run.id, "messages", width)
                words: Locator = page.locator(".work-status .work-status-words")
                await expect(words).to_have_text("Working…")
                bus = manager._runtime.bus
                # The fast model's call is the run's side call: no step of the run's own model, so no typing.
                await bus.emit(run.id, "model_call", _SIDE_CALL, True)
                await expect(words).to_have_text("Working…")
                await expect(page.locator(".work-status")).to_have_attribute("data-kind", "command")
                await bus.emit(
                    run.id, "work_words", {"text": "Gistsmith için kanal araştırıyor", "model": "fast"}, True
                )
                await expect(words).to_have_text("Gistsmith için kanal araştırıyor…")
                waiting = {"step": 1, "came_back": False, "away_after_s": 600, "until": time.time() + 120}
                await bus.emit(run.id, "desktop_waiting_away", waiting, True)
                await expect(words).to_have_text("Waiting for you to step away from the Mac")
                await bus.emit(run.id, "desktop_away", {"step": 1, "end": "away", "waited_s": 3.0}, True)
                await expect(words).to_have_text("Gistsmith için kanal araştırıyor…")
                other: Page = await _open(browser, port, address, run.id, "status", width)
                await expect(other.locator(".work-status-words")).to_have_text("Gistsmith için kanal araştırıyor…")
                async with asyncio.timeout(60):
                    assert (await manager.wait(run.id)).status == "done"
                await page.close()
                await other.close()
            finally:
                await browser.close()


@pytest.mark.parametrize("width", [1440, 390])
async def test_with_messages_only_the_line_opens_the_panel_and_no_press_shows_a_step(
    own_home: Path, width: int
) -> None:
    """Item 2128, the owner's test of 2026-11-28: with the steps hidden, tool calls still showed. With Messages only (a
    chat's own Show steps off is the same choice) a press of the line opens the chat's panel at its Messages, whose Show
    steps shows them, instead of the steps; once the run is over, its answer offers no steps and the line is gone."""
    async with _served(own_home, _SILENT_TURNS) as (manager, address, port):
        run: RunRecord = await _start(manager)
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(headless=True)
            try:
                page: Page = await _open(browser, port, address, run.id, "messages", width)
                line: Locator = page.locator(".work-status")
                await expect(line).to_have_attribute("data-state", "working")
                await expect(line).to_have_attribute("title", "Open this chat's panel")
                await line.click()
                await expect(page.locator(".inspector [data-section='messages']")).to_be_in_viewport()
                await expect(page.locator(".run-thread.steps-shown")).to_have_count(0)
                await expect(page.locator(".tool-sum").locator("visible=true")).to_have_count(0)
                async with asyncio.timeout(60):
                    assert (await manager.wait(run.id)).status == "done"
                await expect(page.locator(".answer .prose")).to_have_text("Done.")
                await expect(page.locator(".answer-steps")).to_be_hidden()
                await expect(line).to_be_hidden()
                await expect(page.locator(".step-run").locator("visible=true")).to_have_count(0)
                await page.close()
            finally:
                await browser.close()


# A run that writes its answer, is told to finish, and finishes with the same words (item 1996, the owner's shot).
_SAID_TWICE: str = "The video has two parts: the park and the arcade screen."
_RESTATED_TURNS: tuple[ScriptedTurn, ...] = (
    ScriptedTurn(text="", calls=(ScriptedCall(tool="list_dir", arguments={"path": "."}),)),
    ScriptedTurn(text=_SAID_TWICE, calls=()),
    ScriptedTurn(text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": _SAID_TWICE, "success": True}),)),
)


@pytest.mark.parametrize("width", [1440, 390])
@pytest.mark.parametrize("work", ["steps", "status", "messages"])
async def test_an_answer_the_finish_says_again_stands_once(own_home: Path, work: str, width: int) -> None:
    """Item 1996: the words the finish restates are its answer, drawn once, and the finish that was taken has no row."""
    async with _served(own_home, _RESTATED_TURNS) as (manager, address, port):
        run: RunRecord = await _start(manager)
        async with asyncio.timeout(30):
            assert (await manager.wait(run.id)).status == "done"
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(headless=True)
            try:
                page: Page = await _open(browser, port, address, run.id, work, width)
                await expect(page.locator(".answer .prose")).to_have_text(_SAID_TWICE)
                shown: list[str] = await page.locator(".run-thread").evaluate_all(
                    "threads => [...threads[0].querySelectorAll('.prose')]"
                    ".filter((node) => node.offsetParent !== null).map((node) => node.textContent.trim())"
                )
                assert shown.count(_SAID_TWICE) == 1, shown
                await expect(page.get_by_text("Finish", exact=True)).to_have_count(0)
                await page.close()
            finally:
                await browser.close()


# A run whose command fails, then answers (item 1996): with Messages only no step shows, the failed one neither.
_FAILING_TURNS: tuple[ScriptedTurn, ...] = (
    ScriptedTurn(text="", calls=(ScriptedCall(tool="read_file", arguments={"path": "no-such-file-1996.txt"}),)),
    ScriptedTurn(text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "Done.", "success": True}),)),
)


@pytest.mark.parametrize("width", [1440, 390])
async def test_messages_only_shows_no_step_a_failed_one_neither(own_home: Path, width: int) -> None:
    """Item 1996, the owner's shot: with the steps hidden an ended run showed every step, its fold opened by a failed
    one. On the web the steps fold out whole with Messages only, a failed one too."""
    async with _served(own_home, _FAILING_TURNS) as (manager, address, port):
        run: RunRecord = await _start(manager)
        async with asyncio.timeout(30):
            assert (await manager.wait(run.id)).status == "done"
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(headless=True)
            try:
                page: Page = await _open(browser, port, address, run.id, "messages", width)
                await expect(page.locator(".answer .prose")).to_have_text("Done.")
                assert await page.locator(".step-run").count() >= 1, "the run has its steps"
                await expect(page.locator(".step-run")).to_be_hidden()
                # No step's row in sight, the failed read's neither, and no line of a call (item 2019).
                await expect(page.locator(".tool-sum").locator("visible=true")).to_have_count(0)
                await expect(page.locator(".say-narration")).to_have_count(0)
                await page.close()
            finally:
                await browser.close()


async def test_a_routines_message_is_one_compact_row_that_unfolds_its_words(own_home: Path, tmp_path: Path) -> None:
    """Owner 2026-11-27: the message a schedule, a watcher or a hook sent into a chat is one compact row, "Routine" and
    its title, never the owner's bubble; a press unfolds the whole message. On a desktop's and a phone's width."""
    goal: str = "A new mail from the bank came. Read it and tell me if it needs an answer today."
    async with _served(own_home, _SILENT_TURNS) as (manager, address, port):
        run: RunRecord = await manager.start(
            goal, "task", SCRIPTED_MODEL, None, "watcher", None, None, "standard", None, "yolo", False, ()
        )
        async with asyncio.timeout(30):
            assert (await manager.wait(run.id)).status == "done"
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(headless=True)
            try:
                for width in (1440, 390):
                    page: Page = await _open(browser, port, address, run.id, "messages", width)
                    row: Locator = page.locator(".routine")
                    await expect(row.locator(".routine-label")).to_have_text("Routine")
                    await expect(row.locator(".routine-title")).to_have_text("A new mail from the bank came")
                    await expect(page.locator(".bubble.user")).to_have_count(0)
                    head: Locator = row.locator(".routine-head")
                    box = await head.bounding_box()
                    assert box is not None and box["height"] >= 44, box
                    await expect(row.locator(".routine-prompt")).to_be_hidden()
                    await head.click()
                    await expect(row.locator(".routine-prompt")).to_have_text(goal)
                    await page.screenshot(path=str(tmp_path / f"routine-{width}.png"))
                    await page.close()
            finally:
                await browser.close()
