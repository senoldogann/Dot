"""Talk to Dot (item 2704): the voice that has to come back. A real Cadence conversation (its speech gate, its
turns, its Gemini Live bridge) runs in the daemon against a stand-in for Google's Live server (``live_stand_in``), and
a real browser with a fake microphone that "speaks" is the page. Every hop is counted: the page's microphone
frames, what the daemon fed Google, what Google answered, what reached the page, what the page's speaker node played,
and the daemon's own log of the session. A session that nothing audible came back from fails here with the table of
hops, which shows where it stopped. The page also runs under Safari's rule for sound (an AudioContext runs only if it
was made in a click), which Chromium does not enforce and the Mac's WebKit does.

Where the stand-in cannot say what Google would: a real Google, a real Smart Turn model and the Mac's WebKit are the
owner's to try (the pull request's checklist)."""

import asyncio
import contextlib
import json
import re
import time
import wave
from collections.abc import AsyncIterator, Awaitable, Callable
from itertools import count
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import httpx
import numpy as np
import pytest
import pytest_asyncio
from channel_stand_ins import PROVIDER, Replies, finish
from live_stand_in import SAID, LiveRecord, start_live_stand_in
from playwright.async_api import Browser, BrowserContext, Page, async_playwright, expect
from structlog.testing import capture_logs
from websockets.asyncio.client import ClientConnection, connect
from websockets.asyncio.server import Server
from websockets.exceptions import ConnectionClosed

from dotagent.agent.manager import RunManager
from dotagent.config import VoiceConfig, load_config
from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.runtime import Runtime, build_runtime, close_runtime
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config
from dotagent.server.links import ui_url
from dotagent.store.models import ThreadRecord
from dotagent.voice import talk_session
from dotagent.voice.talk_bridge import NO_CHOICES
from dotagent.voice.talk_choice import TalkChoice, pace_instruction
from dotagent.voice.talk_session import Conversation, ConversationFactory, SendBytes, SendText, Work, cadence_factory
from dotagent.voice.talk_words import WORDS, TalkWords

pytestmark = pytest.mark.asyncio(loop_scope="module")

TOKEN: str = "talk-voice-token"
KEY: str = "talk-voice-key-not-real"
_WAIT_S: float = 30.0
_FRAME: int = 640  # 20 ms of the page's microphone: 16 kHz mono 16-bit

# The page's own view of its audio: what its microphone sent, what the daemon sent it, and what its speaker node played.
# Installed before any script of the page, so Cadence's client is measured as the daemon serves it.
_PROBE: str = """
(() => {
  const probe = { contexts: [], micFrames: 0, micVoiced: 0, textsOut: [], binaryIn: 0, binaryInBytes: 0, textsIn: [],
    playerMessages: 0, playerLevel: 0, playedMs: 0, errors: [] };
  window.__talk = probe;
  sessionStorage.setItem('dot.opened', '1');
  const Socket = window.WebSocket;
  window.WebSocket = class extends Socket {
    constructor(...args) {
      super(...args);
      this.addEventListener('message', (event) => {
        if (typeof event.data === 'string') {
          try { probe.textsIn.push(JSON.parse(event.data).type); } catch (e) { probe.errors.push(String(e)); }
        } else { probe.binaryIn += 1; probe.binaryInBytes += event.data.byteLength; }
      });
    }
    send(data) {
      if (typeof data === 'string') {
        try { probe.textsOut.push(JSON.parse(data).type); } catch (e) { probe.textsOut.push('ticket'); }
      } else {
        probe.micFrames += 1;
        if (new Int16Array(data.buffer ? data.buffer : data).some((s) => s !== 0)) probe.micVoiced += 1;
      }
      return super.send(data);
    }
  };
  const Context = window.AudioContext || window.webkitAudioContext;
  window.AudioContext = class extends Context {
    constructor(options) { super(options); probe.contexts.push(this); }
  };
  const Node = window.AudioWorkletNode;
  window.AudioWorkletNode = class extends Node {
    constructor(context, name, options) {
      super(context, name, options);
      if (name === 'speaker-player') {
        this.port.addEventListener('message', (event) => {
          probe.playerMessages += 1;
          probe.playerLevel = Math.max(probe.playerLevel, event.data.level);
          probe.playedMs = Math.max(probe.playedMs, event.data.playedMs);
        });
      }
    }
  };
  window.addEventListener('error', (event) => probe.errors.push(event.message));
  window.addEventListener('unhandledrejection', (event) => probe.errors.push(String(event.reason)));
})();
"""

# Safari's rule for sound, which Chromium lets a page's earlier click satisfy for five seconds: an AudioContext runs
# only when it was made, or resumed, in the turn of a click; made after an await it stays suspended, and `resume()` out
# of a click never settles.
_SAFARI_RULE: str = """
(() => {
  let inClick = false;
  document.addEventListener('click', () => { inClick = true; setTimeout(() => { inClick = false; }, 0); }, true);
  const Context = window.AudioContext;
  window.AudioContext = class extends Context {
    constructor(options) {
      super(options);
      if (!inClick) this.suspend();
    }
    resume() { return inClick ? super.resume() : new Promise(() => {}); }
  };
})();
"""


def speech_wav(path: Path) -> None:
    """A fake microphone's recording: the voice clips Cadence ships (spoken, so its speech gate takes them for a
    person), each followed by a pause, at the 48 kHz of a browser's fake device."""
    from cadence.local import server

    clips: list[bytes] = [
        (server.STATIC / "acks" / "Charon" / name).read_bytes()
        for name in ("ack-1-1.pcm", "ack-3-0.pcm", "ack-3-1.pcm", "ack-1-0.pcm", "ack-3-0.pcm")
    ]
    pieces: list[np.ndarray[Any, Any]] = []
    for clip in clips:
        voice: np.ndarray[Any, Any] = np.frombuffer(clip, dtype=np.int16).astype(np.float32)
        count: int = int(len(voice) * 48_000 / 24_000)
        pieces.append(np.interp(np.arange(count) * 24_000 / 48_000, np.arange(len(voice)), voice))
        pieces.append(np.zeros(48_000, dtype=np.float32))
    samples: np.ndarray[Any, Any] = np.concatenate(pieces).astype(np.int16)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(48_000)
        out.writeframes(samples.tobytes())


class CompleteJudge:
    """Smart Turn's stand-in: a pause is the end of the turn."""

    def __call__(self, samples: object) -> float:
        return 0.99


class BrokenConversation:
    """A conversation whose speech gate breaks on the first frame of sound."""

    def __init__(self, send_text: SendText) -> None:
        self._send_text: SendText = send_text

    async def start(self) -> None:
        await self._send_text(json.dumps({"type": "state", "state": "listening"}))

    async def feed_mic(self, pcm: bytes) -> None:
        raise ValueError("the speech gate broke")

    async def say(self, text: str) -> int:
        return 0

    async def aclose(self) -> None:
        return None


class HandingConversation:
    """A conversation whose voice hands a request to Dot (``ask_dot``) soon after it starts, as it does for "do a
    research for me": the request becomes a run of the chat, and the call goes on while it works."""

    def __init__(self, send_text: SendText, work: Work, request: str) -> None:
        self._send_text: SendText = send_text
        self._work: Work = work
        self._request: str = request
        self._handing: asyncio.Task[str] | None = None

    async def start(self) -> None:
        await self._send_text(json.dumps({"type": "state", "state": "listening"}))
        self._handing = asyncio.ensure_future(self._hand())

    async def _hand(self) -> str:
        await asyncio.sleep(1.0)
        return await self._work(self._request, None)

    async def feed_mic(self, pcm: bytes) -> None:
        return None

    async def say(self, text: str) -> int:
        return 0

    async def aclose(self) -> None:
        if self._handing is not None:
            self._handing.cancel()


class Live:
    """What the next sessions' conversations are made of: Cadence's with or without a judge, or a test's own."""

    def __init__(self, records: list[LiveRecord]) -> None:
        self.records: list[LiveRecord] = records
        self.own_turns: bool = False
        self.broken: bool = False
        # The request the voice hands to Dot as soon as the session starts; None for a conversation that hands none.
        self.handing: str | None = None


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def replies() -> Replies:
    return Replies()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def runtime(tmp_path_factory: pytest.TempPathFactory, replies: Replies) -> AsyncIterator[Runtime]:
    home: Path = tmp_path_factory.mktemp("home")
    (home / "config.toml").write_text(
        f'[browser]\nheadless = true\n\n[models]\nmain = "{SCRIPTED_MODEL}"\n\n'
        '[agent]\ngoal_mode = false\nlessons = "off"\nplaybooks = false\n\n'
        "[voice]\nlive = true\n\n"
        "[policy]\nyolo_taint_check = false\n\n"
        '[providers.google]\nbase_url = "http://127.0.0.1:9/v1beta/openai"\nimage_base_url = "http://127.0.0.1:9/v1beta"\n',
        encoding="utf-8",
    )
    patch: pytest.MonkeyPatch = pytest.MonkeyPatch()
    patch.setenv("DOT_HOME", str(home))
    patch.setenv("DOT_CHROME_DIR", str(tmp_path_factory.mktemp("chrome")))
    patch.setenv("GOOGLE_API_KEY", KEY)
    patch.delenv("CADENCE_SMART_TURN", raising=False)
    built: Runtime = await build_runtime(load_config(home / "config.toml"))
    await built.router.register(PROVIDER, replies)
    try:
        yield built
    finally:
        await close_runtime(built)
        patch.undo()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def live() -> AsyncIterator[Live]:
    """Cadence's Gemini Live address, pointed at the stand-in for the whole module."""
    records: list[LiveRecord] = []
    server: Server
    server, url = await start_live_stand_in(records)
    from cadence.local import gemini_live

    patch: pytest.MonkeyPatch = pytest.MonkeyPatch()
    patch.setattr(gemini_live, "URL", url)
    try:
        yield Live(records)
    finally:
        patch.undo()
        server.close()
        await server.wait_closed()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def served(runtime: Runtime, live: Live) -> AsyncIterator[tuple[RunManager, int]]:
    manager: RunManager = RunManager(runtime)
    stopping: asyncio.Event = asyncio.Event()
    listener = bind_listener("127.0.0.1", 0)
    port: int = listener.getsockname()[1]

    async def conversations(voice: VoiceConfig, words: TalkWords, key: str, choice: TalkChoice) -> ConversationFactory:
        assert key == KEY
        if live.handing is not None:
            request: str = live.handing

            def handing(send_bytes: SendBytes, send_text: SendText, work: Work) -> Conversation:
                return HandingConversation(send_text, work, request)

            return handing
        if live.broken:

            def broken(send_bytes: SendBytes, send_text: SendText, work: Work) -> Conversation:
                return BrokenConversation(send_text)

            return broken
        return cadence_factory(
            voice.language, words, voice.model, key, CompleteJudge() if live.own_turns else None, choice
        )

    context: ServerContext = ServerContext(
        runtime=runtime,
        manager=manager,
        scheduler=None,
        token=TOKEN,
        host="127.0.0.1",
        port=port,
        started_at=time.time(),
        stopping=stopping,
        talk=conversations,
    )
    server: DotServer = DotServer(serving_config(create_app(context)), stopping)
    serving: asyncio.Task[None] = asyncio.create_task(server.serve(sockets=[listener]))
    while not server.started:
        assert not serving.done(), "the server stopped while starting"
        await asyncio.sleep(0.05)
    try:
        yield manager, port
    finally:
        server.should_exit = True
        stopping.set()
        await serving
        await manager.shutdown()


def _api(port: int) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url=f"http://127.0.0.1:{port}", headers={"Authorization": f"Bearer {TOKEN}"}, timeout=_WAIT_S
    )


def _events(logs: list[dict[str, Any]], event: str) -> list[dict[str, Any]]:
    return [line for line in logs if line["event"] == event]


async def _logged(logs: list[dict[str, Any]], event: str) -> dict[str, Any]:
    """The daemon's line ``event``, waited for: a session's last line comes after its socket closed."""
    async with asyncio.timeout(_WAIT_S):
        while not _events(logs, event):  # noqa: ASYNC110 - the log has no event of its own
            await asyncio.sleep(0.1)
    return _events(logs, event)[-1]


async def _probe(page: Page) -> dict[str, Any]:
    seen: dict[str, Any] = await page.evaluate(
        """() => ({ ...window.__talk,
          contexts: window.__talk.contexts.map((c) => ({ state: c.state, rate: c.sampleRate })) })"""
    )
    return seen


async def _talk_in_a_browser(
    served: tuple[RunManager, int],
    runtime: Runtime,
    replies: Replies,
    live: Live,
    tmp_path: Path,
    *,
    own_turns: bool,
    safari: bool,
) -> dict[str, Any]:
    """One Talk session in Chromium with a fake microphone that speaks: every hop's count, after the answer had time to
    play and the owner pressed End."""
    manager, port = served
    live.own_turns = own_turns
    live.broken = False
    live.records.clear()
    wav: Path = tmp_path / "speech.wav"
    speech_wav(wav)
    thread: ThreadRecord = await runtime.store.create_thread("Talk", "ui")
    replies.clear()
    replies.push(finish("Hi."))
    async with _api(port) as api:
        started: httpx.Response = await api.post("/api/runs", json={"goal": "Hi", "thread_id": thread.id})
        assert started.status_code == 201, started.text
        async with asyncio.timeout(_WAIT_S):
            await manager.wait(str(started.json()["id"]))
    with capture_logs() as logs:
        async with async_playwright() as playwright:
            browser: Browser = await playwright.chromium.launch(
                channel=runtime.config.browser.channel,
                headless=True,
                args=[
                    "--use-fake-device-for-media-stream",
                    "--use-fake-ui-for-media-stream",
                    f"--use-file-for-fake-audio-capture={wav}",
                ],
            )
            context: BrowserContext = await browser.new_context(permissions=["microphone"])
            page: Page = await context.new_page()
            await page.add_init_script(_PROBE)
            if safari:
                await page.add_init_script(_SAFARI_RULE)
            console: list[str] = []
            page.on("console", lambda message: console.append(f"{message.type}: {message.text}"))
            await page.goto(ui_url("127.0.0.1", port, TOKEN))
            await page.goto(f"http://127.0.0.1:{port}/#/runs/{started.json()['id']}")
            await page.locator(".stage-more").click()
            await page.get_by_role("menuitem", name="Call Dot").click()
            panel = page.locator(".call-screen")
            await expect(panel).to_be_visible()
            seen: dict[str, Any] = await _probe(page)
            deadline: float = time.monotonic() + 15
            while time.monotonic() < deadline and not (
                seen["playerLevel"] > 0.01 and live.records[-1:] and live.records[-1].answers
            ):
                await asyncio.sleep(0.25)
                seen = await _probe(page)
            if await panel.is_visible():
                await panel.locator(".call-end").click()
                await expect(panel).to_have_count(0)
            with contextlib.suppress(TimeoutError):  # the page's report is asserted below, with the hops
                async with asyncio.timeout(5):
                    while not [line for line in _events(logs, "talk_page_report") if line["phase"] == "ended"]:  # noqa: ASYNC110
                        await asyncio.sleep(0.1)
            seen["console"] = console
            await browser.close()
        ended: dict[str, Any] = await _logged(logs, "voice_session_ended")
    return {
        "page": seen,
        "stand_in": [vars(record) for record in live.records],
        "daemon": {"ended": ended, "lines": [line["event"] for line in logs]},
        "log": logs,
    }


@pytest.mark.browser
@pytest.mark.parametrize(
    ("own_turns", "safari"),
    [(False, False), (True, False), (False, True)],
    ids=["google_turns", "own_turns", "google_turns_under_safaris_rule"],
)
async def test_what_the_voice_says_reaches_the_pages_speaker(
    served: tuple[RunManager, int],
    runtime: Runtime,
    replies: Replies,
    live: Live,
    tmp_path: Path,
    own_turns: bool,
    safari: bool,
) -> None:
    """The owner speaks and the voice answers, hop by hop: the page's microphone sends frames with sound in them, the
    daemon feeds Google speech (and the turns, when the daemon decides them), Google's audio and words come back, the
    page's speaker node plays them, and the daemon's log says all of it with counts, never words."""
    hops: dict[str, Any] = await _talk_in_a_browser(
        served, runtime, replies, live, tmp_path, own_turns=own_turns, safari=safari
    )
    page: dict[str, Any] = hops["page"]
    # Google's side first, and the page's played notes counted, so the cut keeps what each hop counted.
    shown: dict[str, Any] = {**page, "textsOut": {text: page["textsOut"].count(text) for text in set(page["textsOut"])}}
    table: str = json.dumps(
        {"stand_in": hops["stand_in"], "daemon": hops["daemon"], "page": shown}, indent=1, default=str
    )[:6000]
    assert [context["state"] for context in page["contexts"]] == ["running"], f"the page's sound is off:\n{table}"
    assert page["micFrames"] > 0, f"the page's microphone sent nothing:\n{table}"
    assert page["micVoiced"] > 0, f"the page's microphone sent only silence:\n{table}"
    assert len(hops["stand_in"]) == 1, f"Google was opened {len(hops['stand_in'])} times:\n{table}"
    google: dict[str, Any] = hops["stand_in"][0]
    assert google["voiced_chunks"] > 0, f"the daemon fed Google no speech:\n{table}"
    assert google["mime_types"] == {"audio/pcm;rate=16000"}, table
    assert google["key_headers"] == [KEY], "the key goes in a header, to Google alone"
    # The daemon decides the turns (own_turns): one at least, each opened turn closed but the last. A voice heard within
    # GOES_ON_S (2 s) of the handover opens the turn again by design (cadence-voice 0.4.0, cadence/local/gemini_live.py:
    # "the sentence goes on after a pause: Smart Turn hears all of it, not half"); GitHub's slower runners play the
    # page's sound past the handover, so they log "the user went on after the turn was handed over; it opens again" and
    # count 2 opened and 1 closed (browser run 47775435325).
    starts, ends = google["activity_starts"], google["activity_ends"]
    if own_turns:
        # One sentence: one turn, or that turn opened once more; never a third, never more closed than opened.
        assert (starts, ends) in ((1, 1), (2, 1), (2, 2)), table
    else:
        assert (starts, ends) == (0, 0), table
    assert google["answers"] >= 1, f"Google was given a turn and said nothing:\n{table}"
    assert page["binaryIn"] > 0, f"Google answered and nothing reached the page:\n{table}"
    assert page["binaryInBytes"] >= google["answer_bytes"] // 2, table
    assert page["playerLevel"] > 0.01, f"the page's speaker played nothing audible:\n{table}"
    assert page["errors"] == [], table
    # The daemon's log of the session: what each hop saw, as counts and seconds.
    ended: dict[str, Any] = hops["daemon"]["ended"]
    assert ended["verdict"] == "talked", ended
    assert ended["why"] == "closed", ended
    assert ended["frames_in"] > 0 and ended["frames_out"] > 0, ended
    assert ended["heard_turns"] >= 1 and ended["heard_s"] > 0, ended
    assert ended["said_turns"] >= 1 and ended["said_s"] > 0, ended
    assert ended["captions_user"] >= 1 and ended["captions_agent"] >= 1, ended
    assert 0 <= ended["first_frame_s"] < 5 and ended["first_audio_s"] >= 0, ended
    lines: list[str] = hops["daemon"]["lines"]
    for event in ("voice_session_started", "voice_page_audio", "voice_first_audio", "voice_heard", "voice_said"):
        assert event in lines, f"{event} is not in the daemon's log: {lines}"
    cadence: list[str] = [line["line"] for line in hops["log"] if line["event"] == "cadence_voice"]
    assert any("Gemini Live session ready" in line for line in cadence), f"Cadence's lines are not logged: {cadence}"
    reports: list[dict[str, Any]] = _events(hops["log"], "talk_page_report")
    assert [(line["phase"], line["audio_context"], line["microphone"]) for line in reports] == [
        ("started", "running", "live"),
        ("ended", "running", "live"),
    ]
    assert (reports[-1]["played"], reports[-1]["why"]) == (True, "stopped"), reports
    # What was heard and said is counted, never written down.
    written: str = json.dumps(hops["log"], default=str)
    assert "hello there" not in written
    assert SAID not in written


async def _session(port: int, thread: ThreadRecord) -> ClientConnection:
    """A socket past the guard and the ticket, as the page's client opens one."""
    async with _api(port) as api:
        answer: httpx.Response = await api.post("/api/voice/sessions", json={"thread_id": thread.id})
    assert answer.status_code == 200, answer.text
    ws: ClientConnection = await connect(
        f"ws://127.0.0.1:{port}/api/voice/live",
        origin=f"http://127.0.0.1:{port}",  # type: ignore[arg-type] # websockets types Origin as a str
        open_timeout=_WAIT_S,
    )
    await ws.send(str(answer.json()["ticket"]))
    return ws


async def _until_ended(ws: ClientConnection, silence: bytes | None) -> list[dict[str, Any]]:
    """The session's text messages up to its ``ended`` state, while the page sends ``silence`` (nothing, when None) as a
    microphone would."""
    messages: list[dict[str, Any]] = []

    async def talk() -> None:
        while silence is not None:
            try:
                await ws.send(silence)
            except ConnectionClosed:
                return
            await asyncio.sleep(0.02)

    sending: asyncio.Task[None] = asyncio.ensure_future(talk())
    try:
        async with asyncio.timeout(_WAIT_S):
            while True:
                message: str | bytes = await ws.recv()
                if isinstance(message, bytes):
                    continue
                data: dict[str, Any] = json.loads(message)
                messages.append(data)
                if data.get("type") == "state" and data.get("state") == "ended":
                    return messages
    finally:
        sending.cancel()


@pytest.mark.parametrize("silence", [None, bytes(_FRAME)], ids=["no_frames", "only_zeros"])
async def test_a_page_that_sends_no_sound_is_told_and_the_log_says_where_it_stopped(
    served: tuple[RunManager, int],
    runtime: Runtime,
    live: Live,
    monkeypatch: pytest.MonkeyPatch,
    silence: bytes | None,
) -> None:
    """A page whose microphone gives nothing (no frame, or a muted one's zeros) is not a session that went well: the
    voice says so in a line of its own, the session ends, and its log line says the page sent nothing."""
    _, port = served
    monkeypatch.setattr(talk_session, "NO_SOUND_WARN_S", 0.5)
    monkeypatch.setattr(talk_session, "NO_SOUND_END_S", 1.5)
    watch = talk_session._watch

    async def watch_on_test_time(
        clock: talk_session._Clock,
        bridge: talk_session.TalkBridge,
        limits: talk_session.TalkLimits,
        live: Callable[[], bool],
        lags: list[float],
        _loop: asyncio.AbstractEventLoop,
        warn: Callable[[talk_session.Silence], Awaitable[None]],
        thread_id: str,
    ) -> str:
        # Keep the real sleeps and socket, but let each watchdog tick advance its clock exactly one second.
        # Otherwise a slow voice handshake or a stalled runner can cross the end deadline before the first tick.
        samples = count(1)
        loop = cast(asyncio.AbstractEventLoop, SimpleNamespace(time=lambda: clock.opened + next(samples) // 2))
        return await watch(clock, bridge, limits, live, lags, loop, warn, thread_id)

    monkeypatch.setattr(talk_session, "_watch", watch_on_test_time)
    live.own_turns = False
    live.broken = False
    thread: ThreadRecord = await runtime.store.create_thread("Talk", "ui")
    words: TalkWords = WORDS["tr"]
    with capture_logs() as logs:
        ws: ClientConnection = await _session(port, thread)
        messages: list[dict[str, Any]] = await _until_ended(ws, silence)
        ended: dict[str, Any] = await _logged(logs, "voice_session_ended")
        await ws.close()
    said: list[dict[str, Any]] = [message for message in messages if message.get("type") == "caption"]
    assert [(line["text"], line["final"]) for line in said] == [(words.no_sound, False), (words.no_sound, True)], said
    verdict: str = "page_sent_nothing" if silence is None else "mic_silent"
    assert (ended["verdict"], ended["why"]) == (verdict, "no_frames" if silence is None else "mic_silent"), ended
    assert ended["frames_in"] == (0 if silence is None else ended["frames_zero"]), ended
    assert _events(logs, "voice_page_silent")[0]["why"] == ended["why"]


async def test_a_session_that_breaks_says_so_and_is_not_filed_as_a_page_that_closed(
    served: tuple[RunManager, int], runtime: Runtime, live: Live
) -> None:
    """What stops a session is in the log as an error with its type, the page is told the voice is gone, and the
    session's last line says it ended in error: it used to end as ``closed``, as if the page had gone."""
    _, port = served
    live.broken = True
    thread: ThreadRecord = await runtime.store.create_thread("Talk", "ui")
    words: TalkWords = WORDS["tr"]
    try:
        with capture_logs() as logs:
            ws: ClientConnection = await _session(port, thread)
            messages: list[dict[str, Any]] = await _until_ended(ws, b"\x01\x02" * (_FRAME // 2))
            ended: dict[str, Any] = await _logged(logs, "voice_session_ended")
            await ws.close()
    finally:
        live.broken = False
    said: list[str] = [str(message["text"]) for message in messages if message.get("type") == "caption"]
    assert said[-1] == words.unreachable, said
    assert _events(logs, "voice_session_failed")[0]["error"] == "ValueError"
    assert (ended["why"], ended["verdict"]) == ("error", "nothing_heard"), ended


@pytest.mark.browser
async def test_a_call_goes_on_when_the_request_it_hands_to_dot_starts_a_run(
    served: tuple[RunManager, int], runtime: Runtime, replies: Replies, live: Live, tmp_path: Path
) -> None:
    """The voice hands a request over, it becomes a new run of the chat, and the page moves to that run (the chat goes
    on at its newest run): the call screen stays open and the page does not close the session. Only End does."""
    manager, port = served
    live.own_turns = False
    live.broken = False
    live.handing = "do a research for me"
    live.records.clear()
    wav: Path = tmp_path / "speech.wav"
    speech_wav(wav)
    thread: ThreadRecord = await runtime.store.create_thread("Talk", "ui")
    replies.clear()
    replies.push(finish("Hi."), finish("The research is done."))
    try:
        async with _api(port) as api:
            started: httpx.Response = await api.post("/api/runs", json={"goal": "Hi", "thread_id": thread.id})
            assert started.status_code == 201, started.text
            async with asyncio.timeout(_WAIT_S):
                await manager.wait(str(started.json()["id"]))
        first: str = str(started.json()["id"])
        # The scripted model offers no reasoning levels, so the chat keeps none for the spoken request's run.
        await runtime.store.set_chat_choices(thread.id, NO_CHOICES)
        with capture_logs() as logs:
            async with async_playwright() as playwright:
                browser: Browser = await playwright.chromium.launch(
                    channel=runtime.config.browser.channel,
                    headless=True,
                    args=[
                        "--use-fake-device-for-media-stream",
                        "--use-fake-ui-for-media-stream",
                        f"--use-file-for-fake-audio-capture={wav}",
                    ],
                )
                context: BrowserContext = await browser.new_context(permissions=["microphone"])
                page: Page = await context.new_page()
                await page.add_init_script(_PROBE)
                await page.goto(ui_url("127.0.0.1", port, TOKEN))
                await page.goto(f"http://127.0.0.1:{port}/#/runs/{first}")
                await page.locator(".stage-more").click()
                await page.get_by_role("menuitem", name="Call Dot").click()
                panel = page.locator(".call-screen")
                await expect(panel).to_be_visible()
                # The request is a run of this chat, and the page goes on at it.
                await expect(page).to_have_url(re.compile(rf"#/runs/(?!{first}$)"), timeout=_WAIT_S * 1000)
                await expect(page.get_by_text("The research is done.").first).to_be_visible(timeout=_WAIT_S * 1000)
                await expect(panel).to_be_visible()
                assert _events(logs, "voice_session_ended") == [], "the page closed the call when the chat went on"
                assert [line for line in _events(logs, "talk_page_report") if line["phase"] == "ended"] == []
                # The call is the chat's, not the first run's page: End on the new page ends it, once.
                await panel.locator(".call-end").click()
                await expect(panel).to_have_count(0)
                ended: dict[str, Any] = await _logged(logs, "voice_session_ended")
                await browser.close()
            reports: list[dict[str, Any]] = [
                line for line in _events(logs, "talk_page_report") if line["phase"] == "ended"
            ]
        assert [line["why"] for line in reports] == ["stopped"], reports
        assert ended["why"] == "closed", ended
    finally:
        live.handing = None


async def _a_chat_to_call_from(served: tuple[RunManager, int], runtime: Runtime, replies: Replies) -> str:
    """A chat with one finished run, whose page has the ⋯ menu's Call; the run's id."""
    manager, port = served
    thread: ThreadRecord = await runtime.store.create_thread("Talk", "ui")
    replies.clear()
    replies.push(finish("Hi."))
    async with _api(port) as api:
        started: httpx.Response = await api.post("/api/runs", json={"goal": "Hi", "thread_id": thread.id})
        assert started.status_code == 201, started.text
        async with asyncio.timeout(_WAIT_S):
            await manager.wait(str(started.json()["id"]))
    return str(started.json()["id"])


async def _no_call_is_open(port: int) -> None:
    """The daemon's one Talk session has ended: a new call is not refused as 'already talking'."""
    async with _api(port) as api:
        async with asyncio.timeout(_WAIT_S):
            while (await api.get("/api/voice/talk")).json()["talking_in"] is not None:  # noqa: ASYNC110
                await asyncio.sleep(0.1)


async def _open_the_call(page: Page, port: int, run: str) -> Any:
    await page.goto(ui_url("127.0.0.1", port, TOKEN))
    await page.goto(f"http://127.0.0.1:{port}/#/runs/{run}")
    await page.locator(".stage-more").click()
    await page.get_by_role("menuitem", name="Call Dot").click()
    panel = page.locator(".call-screen")
    await expect(panel).to_be_visible()
    return panel


async def _setup_of_the_last_session(live: Live, voice: str, pace_line: str) -> dict[str, Any]:
    """The newest session Google was opened with, once it has the voice and the line about the pace."""
    async with asyncio.timeout(_WAIT_S):
        while True:
            setups: list[dict[str, Any]] = [dict(record.setups[0]) for record in live.records if record.setups]
            if setups:
                last: dict[str, Any] = setups[-1]
                voice_config: dict[str, Any] = last["generationConfig"].get("speechConfig", {}).get("voiceConfig", {})
                said: str = last["systemInstruction"]["parts"][0]["text"]
                if voice_config.get("prebuiltVoiceConfig", {}).get("voiceName") == voice and said.endswith(pace_line):
                    return last
            await asyncio.sleep(0.1)


@pytest.mark.browser
async def test_the_call_screens_voice_speed_and_background_are_chosen_applied_and_kept(
    served: tuple[RunManager, int], runtime: Runtime, replies: Replies, live: Live, tmp_path: Path
) -> None:
    """Item 2767: the gear opens "Voice settings"; a background applies at once and is dark; a voice and a speed change
    the live session (a new Google session in the new voice, with the speed told to the model in its instruction); the
    sheet closes on Escape and the call goes on; after a reload the same choices are on the screen and in the next
    call's first session."""
    _, port = served
    live.own_turns = False
    live.broken = False
    live.records.clear()
    wav: Path = tmp_path / "speech.wav"
    speech_wav(wav)
    run: str = await _a_chat_to_call_from(served, runtime, replies)
    fast: str = pace_instruction("tr", "fast").strip()
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(
            channel=runtime.config.browser.channel,
            headless=True,
            args=[
                "--use-fake-device-for-media-stream",
                "--use-fake-ui-for-media-stream",
                f"--use-file-for-fake-audio-capture={wav}",
            ],
        )
        context: BrowserContext = await browser.new_context(permissions=["microphone"])
        page: Page = await context.new_page()
        await page.add_init_script(_PROBE)
        panel = await _open_the_call(page, port, run)
        # Nothing chosen yet: the first session speaks in the first voice, the theme's plain surface is behind the card.
        await _setup_of_the_last_session(live, "Kore", "")
        await expect(panel.locator(":scope > .call-backdrop")).to_have_attribute("data-backdrop", "plain")
        await expect(panel).not_to_have_attribute("data-dark", "")
        gear = panel.get_by_role("button", name="Voice settings")
        await gear.click()
        sheet = panel.locator(".call-sheet")
        await expect(sheet).to_be_visible()
        await expect(sheet.get_by_role("dialog")).to_have_count(0)
        # Four female and four male voices, each labelled; four speeds; seven backgrounds, each a live preview.
        await expect(sheet.locator(".call-voice")).to_have_count(8)
        await expect(sheet.get_by_role("radio", name="Kore, Female")).to_have_attribute("aria-checked", "true")
        await expect(sheet.get_by_role("radio", name="Charon, Male")).to_have_attribute("aria-checked", "false")
        await expect(sheet.locator(".call-pace")).to_have_count(4)
        await expect(sheet.locator(".call-swatch")).to_have_count(7)
        await expect(sheet.locator(".call-swatch .call-backdrop[data-backdrop='aurora'] > span")).to_have_count(4)
        # The background applies at once, and its layers move (nothing asked for stillness).
        await sheet.locator(".call-swatch[data-backdrop='aurora']").click()
        await expect(panel.locator(":scope > .call-backdrop")).to_have_attribute("data-backdrop", "aurora")
        await expect(panel).to_have_attribute("data-dark", "")
        moving: str = await panel.locator(":scope > .call-backdrop > .bd-a").evaluate(
            "(n) => getComputedStyle(n).animationName"
        )
        assert moving == "bd-sway", moving
        # A speed and a voice: the live session is replaced by one in the voice, told the speed.
        await sheet.locator(".call-pace[data-pace='fast']").click()
        await sheet.locator(".call-voice[data-voice='Puck']").click()
        setup: dict[str, Any] = await _setup_of_the_last_session(live, "Puck", fast)
        assert setup["generationConfig"]["speechConfig"]["voiceConfig"] == {
            "prebuiltVoiceConfig": {"voiceName": "Puck"}
        }
        # Escape closes the sheet first and the call goes on; the gear has the focus again.
        await page.keyboard.press("Escape")
        await expect(sheet).to_have_count(0)
        await expect(panel).to_be_visible()
        await expect(gear).to_be_focused()
        await expect(panel.locator(".call-state")).to_have_text(re.compile("Listening|Thinking|Speaking"))
        await panel.locator(".call-end").click()
        await expect(panel).to_have_count(0)
        await _no_call_is_open(port)
        # Reloaded: the same choices, on the screen and in the first session of the next call.
        live.records.clear()
        await page.reload()
        panel = await _open_the_call(page, port, run)
        await expect(panel.locator(":scope > .call-backdrop")).to_have_attribute("data-backdrop", "aurora")
        await _setup_of_the_last_session(live, "Puck", fast)
        await panel.get_by_role("button", name="Voice settings").click()
        await expect(panel.get_by_role("radio", name="Puck, Male")).to_have_attribute("aria-checked", "true")
        await expect(panel.locator(".call-pace[data-pace='fast']")).to_have_attribute("aria-checked", "true")
        await expect(panel.locator(".call-swatch[data-backdrop='aurora']")).to_have_attribute("aria-checked", "true")
        assert (await _probe(page))["errors"] == []
        await panel.get_by_role("button", name="Done").click()
        await panel.locator(".call-end").click()
        await expect(panel).to_have_count(0)
        await browser.close()
    await _no_call_is_open(port)


@pytest.mark.browser
async def test_under_reduced_motion_every_background_is_a_still_frame_and_a_kept_choice_starts_the_call(
    served: tuple[RunManager, int], runtime: Runtime, replies: Replies, live: Live, tmp_path: Path
) -> None:
    """Item 2767: a browser that asks for reduced motion gets no animation in a background or in its previews, and a
    voice and speed kept from an earlier visit are the first session's."""
    _, port = served
    live.own_turns = False
    live.broken = False
    live.records.clear()
    wav: Path = tmp_path / "speech.wav"
    speech_wav(wav)
    run: str = await _a_chat_to_call_from(served, runtime, replies)
    kept: str = json.dumps({"voice": "Orus", "pace": "slow", "background": "nebula"})
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(
            channel=runtime.config.browser.channel,
            headless=True,
            args=[
                "--use-fake-device-for-media-stream",
                "--use-fake-ui-for-media-stream",
                f"--use-file-for-fake-audio-capture={wav}",
            ],
        )
        context: BrowserContext = await browser.new_context(permissions=["microphone"], reduced_motion="reduce")
        page: Page = await context.new_page()
        await page.add_init_script(_PROBE)
        await page.add_init_script(f"localStorage.setItem('dot.talkSettings', {json.dumps(kept)});")
        panel = await _open_the_call(page, port, run)
        await _setup_of_the_last_session(live, "Orus", pace_instruction("tr", "slow").strip())
        await expect(panel.locator(":scope > .call-backdrop")).to_have_attribute("data-backdrop", "nebula")
        await panel.get_by_role("button", name="Voice settings").click()
        layers: list[str] = await panel.locator(".call-backdrop > span").evaluate_all(
            "(nodes) => nodes.map((n) => getComputedStyle(n).animationName)"
        )
        assert len(layers) == 4 + 4 * 5, (
            layers
        )  # the screen's four, and four layers in each of the five living previews
        assert set(layers) == {"none"}, layers
        # The sheet is modal over the call: Escape closes it before End is reached.
        await page.keyboard.press("Escape")
        await expect(panel.locator(".call-sheet")).to_have_count(0)
        await panel.locator(".call-end").click()
        await expect(panel).to_have_count(0)
        await browser.close()
    await _no_call_is_open(port)
