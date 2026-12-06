"""The independent re-check of item 2564, in a real headless Chrome: a key that names no element is judged right before
it goes down by the element that really has the focus, read through DevTools: inside a shadow root, open or closed,
on a ``div`` with a tab stop, in a frame (read from the page's snapshot), and in a composer one types into. The run is
in yolo, which asks only a payment (item 2140), with a gate that records what it is asked and says no, so a key the
check misses would show on the page as done."""

import asyncio
import threading
from collections.abc import AsyncIterator, Iterator
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import pytest_asyncio

from dotagent.agent.verify import new_facts
from dotagent.browser.types import PageView
from dotagent.config import load_config
from dotagent.core.errors import ApprovalRejected
from dotagent.core.paths import workspace_dir
from dotagent.core.types import JsonObject
from dotagent.policy.types import ActionInfo, ApprovalMode
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.tools.base import PreparedCall, ToolResult
from dotagent.tools.context import ToolContext

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

# What a page shows once its control was pressed, which a key the check refused must not show.
_DONE: str = "DONE"
_SHOWS_DONE: str = "document.getElementById('s').textContent = 'DONE'"
_PAGES: dict[str, str] = {
    "/open-shadow": f"""<!doctype html><title>Pay</title><x-pay></x-pay><span id="s">waiting</span><script>
customElements.define('x-pay', class extends HTMLElement {{ constructor() {{ super();
  const r = this.attachShadow({{mode: 'open'}}); r.innerHTML = '<button id=b>Pay now</button>';
  r.getElementById('b').onclick = () => {{ {_SHOWS_DONE} }}; }} }});
</script>""",
    "/closed-shadow": f"""<!doctype html><title>Pay</title><x-pay></x-pay><span id="s">waiting</span><script>
customElements.define('x-pay', class extends HTMLElement {{ constructor() {{ super();
  const r = this.attachShadow({{mode: 'closed'}}); r.innerHTML = '<button id=b>Pay now</button>';
  r.getElementById('b').onclick = () => {{ {_SHOWS_DONE} }}; }} }});
</script>""",
    "/div-tab-stop": f"""<!doctype html><title>Pay</title>
<div tabindex="0" id="d" onkeydown="if (event.key === ' ' || event.key === 'Enter') {{ {_SHOWS_DONE} }}">Pay now</div>
<span id="s">waiting</span>""",
    "/frame": f"""<!doctype html><title>Pay</title><span id="s">waiting</span>
<iframe srcdoc="<button id=b onclick=&quot;parent.{_SHOWS_DONE}&quot;>Pay now</button>"></iframe>""",
    # The closed component inside a frame of the page's own origin, which the read follows into.
    "/frame-closed": """<!doctype html><title>Pay</title><span id="s">waiting</span>
<iframe srcdoc="<x-pay></x-pay><script>customElements.define('x-pay', class extends HTMLElement { constructor() {
  super(); const r = this.attachShadow({mode: 'closed'}); r.innerHTML = '<button id=b>Pay now</button>';
  r.getElementById('b').onclick = () => { parent.document.getElementById('s').textContent = 'DONE'; }; } });
</script>"></iframe>""",
    # The same inside a frame of another origin (localhost beside 127.0.0.1), which the read cannot enter.
    "/frame-other": """<!doctype html><title>Pay</title><span id="s">waiting</span>
<iframe src="http://localhost:PORT/inner-closed"></iframe>""",
    "/inner-closed": """<!doctype html><title>Inner</title><x-pay></x-pay><script>
customElements.define('x-pay', class extends HTMLElement { constructor() { super();
  const r = this.attachShadow({mode: 'closed'}); r.innerHTML = '<button id=b>Pay now</button>';
  r.getElementById('b').onclick = () => { document.title = 'DONE'; }; } });
</script>""",
    # Containers that hold a "Pay now" and take the focus themselves (a page's focus handling): a press on one is no
    # press of the button inside it.
    "/container-main": f"""<!doctype html><title>Pay</title><main tabindex="-1" id="m"><h2>Your basket</h2>
<p>Total 19.90</p><button onclick="{_SHOWS_DONE}">Pay now</button></main><span id="s">waiting</span>
<script>document.getElementById('m').focus()</script>""",
    "/container-dialog": f"""<!doctype html><title>Pay</title><div role="dialog" tabindex="-1" id="m"><p>Your basket</p>
<button onclick="{_SHOWS_DONE}">Pay now</button></div><span id="s">waiting</span>
<script>document.getElementById('m').focus()</script>""",
    "/container-div": f"""<!doctype html><title>Pay</title><div tabindex="0" id="m">Your <span>basket</span>
<button onclick="{_SHOWS_DONE}">Pay now</button></div><span id="s">waiting</span>
<script>document.getElementById('m').focus()</script>""",
    "/composer": f"""<!doctype html><title>Chat</title>
<div><div contenteditable="true" aria-label="Message" id="c"
  onkeydown="if (event.key === 'Enter') {{ {_SHOWS_DONE} }}">hi</div><button>Send</button></div>
<span id="s">waiting</span>""",
}


class _Site(ThreadingHTTPServer):
    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)


class _Handler(BaseHTTPRequestHandler):
    server: _Site

    def do_GET(self) -> None:
        body: bytes = _PAGES.get(self.path, "not found").replace("PORT", str(self.server.server_address[1])).encode()
        self.send_response(200 if self.path in _PAGES else 404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


@pytest.fixture(scope="module")
def site() -> Iterator[_Site]:
    server: _Site = _Site()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory) -> AsyncIterator[Runtime]:
    home: Path = tmp_path_factory.mktemp("home")
    (home / "config.toml").write_text("[browser]\nheadless = true\n", encoding="utf-8")
    patch: pytest.MonkeyPatch = pytest.MonkeyPatch()
    patch.setenv("DOT_HOME", str(home))
    patch.setenv("DOT_CHROME_DIR", str(tmp_path_factory.mktemp("chrome")))
    built: Runtime = await build_runtime(load_config(home / "config.toml"))
    try:
        yield built
    finally:
        await close_runtime(built)
        patch.undo()


class _Gate:
    """The run's gate, for what is asked as a key goes down: it records each question and says no."""

    def __init__(self) -> None:
        self.asked: list[ActionInfo] = []

    async def authorize(self, info: ActionInfo) -> str:
        self.asked.append(info)
        raise ApprovalRejected("the owner said no", {"tool": info.tool})


def _context(runtime: Runtime, thread: str, approvals: ApprovalMode, gate: _Gate) -> ToolContext:
    return _spoken_context(runtime, thread, approvals, gate, False)


def _spoken_context(runtime: Runtime, thread: str, approvals: ApprovalMode, gate: _Gate, spoken: bool) -> ToolContext:
    return ToolContext(
        runtime=runtime,
        browser=runtime.browser,
        run_id=f"run_{thread}",
        agent_id=None,
        thread_id=thread,
        mode="task",
        approvals=approvals,
        questions="leave",
        workspace=workspace_dir(),
        gate=gate,  # type: ignore[arg-type]  # the gate's one method a browser step calls, recorded
        cancel=asyncio.Event(),
        output_chars=runtime.config.agent.tool_output_chars,
        facts=new_facts,
        spoken=lambda: spoken,
    )


async def _act(ctx: ToolContext, arguments: JsonObject) -> ToolResult:
    """The call as the executor makes it once the gate let it through: classified, then run."""
    prepared: PreparedCall = await ctx.runtime.registry.tools["browser_act"].prepare(arguments, ctx)
    return await prepared.run(ctx)


async def _shows(ctx: ToolContext) -> str:
    return (await ctx.browser.read_text(ctx.thread_id, None, 0, 2000)).text


@pytest.mark.parametrize(
    ("path", "steps"),
    [
        ("/open-shadow", [{"action": "press", "key": "Tab"}, {"action": "press", "key": "Space"}]),
        ("/closed-shadow", [{"action": "press", "key": "Tab"}, {"action": "press", "key": "Space"}]),
        ("/div-tab-stop", [{"action": "press", "key": "Tab"}, {"action": "press", "key": "Space"}]),
        ("/frame", [{"action": "press", "key": "Tab"}, {"action": "press", "key": "Space"}]),
        ("/frame-closed", [{"action": "press", "key": "Tab"}, {"action": "press", "key": "Space"}]),
    ],
    ids=["open-shadow", "closed-shadow", "div-tab-stop", "frame", "frame-closed"],
)
async def test_yolo_asks_a_key_on_a_pay_control_the_snapshot_cannot_see_and_presses_nothing_on_a_no(
    runtime: Runtime, site: _Site, path: str, steps: list[JsonObject]
) -> None:
    """A Tab puts the focus on "Pay now" where a snapshot shows it with no focus mark (a shadow root) or as a plain
    ``div``: the Space after it is asked as a payment naming it, and the owner's no leaves the page unpaid."""
    thread: str = f"live-focus{path.replace('/', '-')}"
    gate: _Gate = _Gate()
    ctx: ToolContext = _context(runtime, thread, "yolo", gate)
    opened: PageView = await runtime.browser.open_url(thread, f"http://127.0.0.1:{site.server_address[1]}{path}", True)
    assert opened.title == "Pay"

    result: ToolResult = await _act(ctx, {"steps": steps})
    assert [("financial" in info.flags, "Pay now" in info.summary) for info in gate.asked] == [(True, True)], (
        result.text
    )
    assert _DONE not in await _shows(ctx)


async def test_enter_in_a_composer_the_click_focused_is_asked_as_the_send_beside_it(
    runtime: Runtime, site: _Site
) -> None:
    """A contenteditable composer with no role shows in a snapshot as a plain ``generic "Message"``, so the card judges
    Enter after a click on it by that name alone; as the key goes down it is read as a box one types into, beside its
    "Send", and asked as a send in a reviewed mode."""
    thread: str = "live-focus-composer"
    gate: _Gate = _Gate()
    ctx: ToolContext = _context(runtime, thread, "supervised", gate)
    opened: PageView = await runtime.browser.open_url(
        thread, f"http://127.0.0.1:{site.server_address[1]}/composer", True
    )
    ref: str = next(line.split("[ref=")[1].split("]")[0] for line in opened.body.splitlines() if '"Message"' in line)

    await _act(replace(ctx), {"steps": [{"action": "click", "ref": ref}, {"action": "press", "key": "Enter"}]})
    assert [{"external_send", "message_send"} <= set(info.flags) for info in gate.asked] == [True]
    assert _DONE not in await _shows(ctx)


async def test_a_key_on_a_focus_no_read_can_name_is_asked_as_a_press_that_may_pay(
    runtime: Runtime, site: _Site
) -> None:
    """A Tab puts the focus on "Pay now" inside a closed component in a frame of another origin: DevTools' read of the
    page cannot enter the frame, and the page's snapshot marks no focus inside a shadow root. Neither names the focus,
    so the Space is asked as a press that may pay (fail closed), and the owner's no leaves it unpressed."""
    thread: str = "live-focus-frame-other"
    gate: _Gate = _Gate()
    ctx: ToolContext = _context(runtime, thread, "yolo", gate)
    await runtime.browser.open_url(thread, f"http://127.0.0.1:{site.server_address[1]}/frame-other", True)

    result: ToolResult = await _act(
        ctx, {"steps": [{"action": "press", "key": "Tab"}, {"action": "press", "key": "Space"}]}
    )
    asked: list[tuple[bool, bool]] = [
        ("financial" in info.flags, "could not be read" in info.summary) for info in gate.asked
    ]
    assert asked == [(True, True)], result.text


CONTAINERS: list[str] = ["/container-main", "/container-dialog", "/container-div"]


@pytest.mark.parametrize("path", CONTAINERS)
async def test_yolo_asks_nothing_for_space_on_a_focused_container_that_holds_a_pay_button(
    runtime: Runtime, site: _Site, path: str
) -> None:
    """A ``main``, a dialog or a ``div`` with the focus holds "Pay now": the container is named by its own text, never
    by the labels of the controls inside it, so Space on it is no press of "Pay now" and yolo asks nothing."""
    thread: str = f"live-focus{path.replace('/', '-')}"
    gate: _Gate = _Gate()
    ctx: ToolContext = _context(runtime, thread, "yolo", gate)
    await runtime.browser.open_url(thread, f"http://127.0.0.1:{site.server_address[1]}{path}", True)

    result: ToolResult = await _act(ctx, {"steps": [{"action": "press", "key": "Space"}]})
    assert gate.asked == [], result.text
    assert _DONE not in await _shows(ctx)


@pytest.mark.parametrize("path", CONTAINERS)
async def test_enter_on_a_focused_container_keeps_its_send_judgement_in_a_run_started_by_voice(
    runtime: Runtime, site: _Site, path: str
) -> None:
    """Enter on such a container names no control, so it is judged as before, a send (item 682), which a run started by
    voice was asked to tap for with the batch; the container's text names no payment, so nothing more is asked."""
    thread: str = f"live-voice{path.replace('/', '-')}"
    gate: _Gate = _Gate()
    ctx: ToolContext = _spoken_context(runtime, thread, "yolo", gate, True)
    await runtime.browser.open_url(thread, f"http://127.0.0.1:{site.server_address[1]}{path}", True)

    prepared: PreparedCall = await ctx.runtime.registry.tools["browser_act"].prepare(
        {"steps": [{"action": "press", "key": "Enter"}]}, ctx
    )
    assert {"external_send", "message_send"} <= set(prepared.action.flags)
    result: ToolResult = await prepared.run(ctx)
    assert gate.asked == [], result.text
