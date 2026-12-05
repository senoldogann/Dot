"""A Talk session (item 2652): the page's microphone and speaker to Gemini Live through Cadence, over the daemon's one
WebSocket, ``/api/voice/live``.

The socket's first message is the ticket (:mod:`dotagent.voice.talk_tickets`), read within :data:`FIRST_MESSAGE_S`;
nothing of Cadence starts before it is checked, and anything else closes the socket with 1008. Then the page's frames
go to the conversation (``feed_mic``) and its control messages to Cadence's own reader (``handle_control``, its test
controls off), and what the conversation says goes back. A session ends when the page stops it or the socket drops,
after ``[voice] idle_minutes`` with nobody speaking and no work call open, at ``[voice] most_minutes`` whatever happens,
or when the page sends more than :data:`MOST_FRAMES_PER_S` frames a second or a frame larger than :data:`MOST_FRAME`.
While it is open the daemon's loop lag is measured each second, and its p50 and p99 are logged as it ends
(``voice_session_ended``): the threshold the design set is 50 ms at p99.

Cadence is imported only here and only when a session starts (:func:`load_cadence`): onnxruntime has no wheel for an
Intel Mac, which goes without it, and ``POST /api/voice/sessions`` says so before any socket.
"""

import asyncio
import dataclasses
import json
import os
import statistics
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Protocol

from starlette.websockets import WebSocket, WebSocketState

from dotagent.config import VoiceConfig
from dotagent.core.logs import get_logger
from dotagent.voice.talk_bridge import StatusSink, TalkBridge
from dotagent.voice.talk_tickets import TICKET_MAX_CHARS, Redeemed, Tickets
from dotagent.voice.talk_words import TalkLanguage, TalkWords

if TYPE_CHECKING:
    from cadence.local.turn_end import Judge

log = get_logger(__name__)

FIRST_MESSAGE_S: float = 5.0
MOST_FRAME: int = 1 << 20
MOST_FRAMES_PER_S: int = 100
_POLICY_CLOSE: int = 1008
_ERROR_CLOSE: int = 1011
_TICK_S: float = 1.0
# The variable that makes Cadence load a Smart Turn model of its own, which it does not check against its sha256.
UNSAFE_ENVIRONMENT: tuple[str, ...] = ("CADENCE_SMART_TURN",)
# What the page is told the conversation's lines are about, to tell its idle time by.
_ACTIVE_KINDS: frozenset[str] = frozenset({"caption", "gate", "speech"})

type SendBytes = Callable[[bytes], Awaitable[None]]
type SendText = Callable[[str], Awaitable[None]]
type Work = Callable[[str, StatusSink | None], Awaitable[str]]
type RefusalCode = Literal["off", "unavailable", "missing_key", "unsafe_environment", "talking"]


class Conversation(Protocol):
    """What a session needs of its conversation: Cadence's ``GeminiLiveConversation``, or a test's stand-in."""

    async def start(self) -> None: ...

    async def feed_mic(self, pcm: bytes) -> None: ...

    async def say(self, text: str) -> int: ...

    async def aclose(self) -> None: ...


type ConversationFactory = Callable[[SendBytes, SendText, Work], Conversation]
# Builds a session's conversations from the voice's settings, its words and the key (Cadence's own, or a test's).
type FactoryMaker = Callable[[VoiceConfig, TalkWords, str], Awaitable[ConversationFactory]]
# Reads a page's control message into the conversation (Cadence's ``handle_control``, its test controls off).
type ControlReader = Callable[[Conversation, str], Awaitable[None]]


@dataclass(frozen=True)
class TalkLimits:
    idle_s: float
    most_s: float


@dataclass(frozen=True)
class Readiness:
    """Whether Talk can start on this Mac, from what is known before a ticket: the owner's switch, Cadence, the key, the
    daemon's environment."""

    live: bool
    cadence: bool
    key: bool
    unsafe_environment: bool


def talk_refusal(ready: Readiness) -> RefusalCode | None:
    """Why Talk cannot start, the first reason the owner can act on; ``None`` when it can."""
    if not ready.live:
        return "off"
    if not ready.cadence:
        return "unavailable"
    if ready.unsafe_environment:
        return "unsafe_environment"
    if not ready.key:
        return "missing_key"
    return None


def unsafe_environment(environment: dict[str, str]) -> bool:
    return any(environment.get(name) for name in UNSAFE_ENVIRONMENT)


def cadence_static() -> Path:
    """The folder of Cadence's page client (``cadence-voice.js``), its worklets and its sounds."""
    from cadence.local.server import STATIC

    return STATIC


def cadence_importable() -> bool:
    """Whether Cadence's voice is installed here (not on an Intel Mac)."""
    try:
        import cadence.local.gemini_live  # noqa: F401 - imported only where it is there
    except ImportError:
        return False
    return True


def _lag_line(lags: list[float]) -> dict[str, float]:
    if not lags:
        return {"lag_p50_ms": 0.0, "lag_p99_ms": 0.0}
    ordered: list[float] = sorted(lags)
    p99: float = ordered[min(len(ordered) - 1, round(0.99 * (len(ordered) - 1)))]
    return {"lag_p50_ms": round(statistics.median(ordered) * 1000, 1), "lag_p99_ms": round(p99 * 1000, 1)}


class _Clock:
    """When the session last heard or said something, and how fast the page sends."""

    def __init__(self, now: float) -> None:
        self.opened: float = now
        self.active: float = now
        self._second: int = int(now)
        self._frames: int = 0

    def frame(self, now: float) -> bool:
        """Count a frame; false when it is more than the page may send in a second."""
        second: int = int(now)
        if second != self._second:
            self._second, self._frames = second, 0
        self._frames += 1
        return self._frames <= MOST_FRAMES_PER_S


async def _first_message(ws: WebSocket) -> str | None:
    """The socket's first message when it is text of a ticket's size and comes in time; ``None`` otherwise."""
    try:
        message = await asyncio.wait_for(ws.receive(), FIRST_MESSAGE_S)
    except TimeoutError:
        return None
    text: object = message.get("text")
    if message.get("type") != "websocket.receive" or not isinstance(text, str) or len(text) > TICKET_MAX_CHARS:
        return None
    return text


async def serve_talk(
    ws: WebSocket,
    tickets: Tickets,
    factory: Callable[[], Awaitable[ConversationFactory]],
    read_control: ControlReader,
    bridge_for: Callable[[str], TalkBridge],
    words: TalkWords,
    limits: TalkLimits,
) -> None:
    """One Talk session on ``ws``, already past the guard's checks, until it ends."""
    await ws.accept()
    text: str | None = await _first_message(ws)
    outcome: Redeemed | None = None if text is None else await tickets.redeem(text, time.time())
    if outcome is None or outcome.thread_id is None:
        log.warning("voice_session_refused", why="no ticket" if outcome is None else outcome.refused)
        await ws.close(_POLICY_CLOSE, "unauthorized")
        return
    try:
        await _talk(ws, await factory(), read_control, bridge_for(outcome.thread_id), words, limits, outcome.thread_id)
    finally:
        await tickets.end()


async def _talk(
    ws: WebSocket,
    factory: ConversationFactory,
    read_control: ControlReader,
    bridge: TalkBridge,
    words: TalkWords,
    limits: TalkLimits,
    thread_id: str,
) -> None:
    loop: asyncio.AbstractEventLoop = asyncio.get_running_loop()
    clock: _Clock = _Clock(loop.time())
    closed: asyncio.Event = asyncio.Event()

    async def send_bytes(data: bytes) -> None:
        if not closed.is_set():
            await ws.send_bytes(data)

    async def send_text(data: str) -> None:
        if closed.is_set():
            return
        # Cadence's protocol messages are JSON objects, each with its type.
        if json.loads(data).get("type") in _ACTIVE_KINDS:
            clock.active = loop.time()
        await ws.send_text(data)

    from cadence.local import protocol

    conversation: Conversation = factory(send_bytes, send_text, bridge.work)
    lags: list[float] = []
    end: str = "closed"
    await send_text(protocol.hello())
    try:
        await conversation.start()
    except RuntimeError as error:
        # Cadence's refusal of the connection or of the setup (a bad key, a model it does not know): said and shown.
        log.warning("voice_session_refused_by_google", chat=thread_id, error=str(error))
        await send_text(protocol.caption("agent", str(error), final=True))
        await send_text(json.dumps({"type": "state", "state": "ended"}))
        closed.set()
        await conversation.aclose()
        await ws.close(_ERROR_CLOSE, "the voice service refused the session")
        return
    log.info("voice_session_started", chat=thread_id)
    watch: asyncio.Task[str] = asyncio.ensure_future(_watch(clock, bridge, limits, lags, loop))
    reading: asyncio.Task[str] = asyncio.ensure_future(_read(ws, conversation, read_control, clock, loop))
    try:
        done, _ = await asyncio.wait({watch, reading}, return_when=asyncio.FIRST_COMPLETED)
        end = next(iter(done)).result()
        if end in ("idle", "most"):
            await send_text(protocol.caption("agent", words.idle if end == "idle" else words.too_long, final=True))
            await send_text(json.dumps({"type": "state", "state": "ended"}))
    finally:
        watch.cancel()
        reading.cancel()
        closed.set()
        await conversation.aclose()
        if WebSocketState.DISCONNECTED not in (ws.client_state, ws.application_state):
            await ws.close(_POLICY_CLOSE if end == "flood" else 1000)
        log.info(
            "voice_session_ended",
            chat=thread_id,
            why=end,
            minutes=round((loop.time() - clock.opened) / 60, 1),
            **_lag_line(lags),
        )


async def _read(
    ws: WebSocket,
    conversation: Conversation,
    read_control: ControlReader,
    clock: _Clock,
    loop: asyncio.AbstractEventLoop,
) -> str:
    """Feed the page's frames to the conversation until the socket closes or the page sends too much."""
    while True:
        message = await ws.receive()
        if message.get("type") == "websocket.disconnect":
            return "closed"
        if not clock.frame(loop.time()):
            log.warning("voice_session_flooded", most_per_s=MOST_FRAMES_PER_S)
            return "flood"
        data: object = message.get("bytes")
        text: object = message.get("text")
        if isinstance(data, bytes):
            if len(data) > MOST_FRAME:
                log.warning("voice_frame_too_large", bytes=len(data))
                return "flood"
            await conversation.feed_mic(data)
        elif isinstance(text, str):
            await read_control(conversation, text)


async def _watch(
    clock: _Clock, bridge: TalkBridge, limits: TalkLimits, lags: list[float], loop: asyncio.AbstractEventLoop
) -> str:
    """End the session when it was idle or open too long; measure the loop's lag each tick meanwhile."""
    while True:
        asked: float = loop.time()
        await asyncio.sleep(_TICK_S)
        now: float = loop.time()
        lags.append(max(0.0, now - asked - _TICK_S))
        if now - clock.opened >= limits.most_s:
            return "most"
        if bridge.open_calls == 0 and now - clock.active >= limits.idle_s:
            return "idle"


def cadence_factory(
    language: TalkLanguage, words: TalkWords, model: str, api_key: str, judge: "Judge | None"
) -> ConversationFactory:
    """Conversations of Cadence's Gemini Live with Dot's copy: its persona with Dot's rules, its lines for a busy call
    and a lost connection, the key given (never ``GEMINI_API_KEY``), and the addressee judge off whatever the
    environment says."""
    from cadence.local.gemini_live import GeminiLiveConversation
    from cadence.locales import voice_en, voice_tr

    base = voice_tr.COPY if language == "tr" else voice_en.COPY
    copy = dataclasses.replace(
        base, persona=base.persona + words.persona, work_busy=words.busy, unreachable=words.unreachable
    )

    def make(send_bytes: SendBytes, send_text: SendText, work: Work) -> Conversation:
        return GeminiLiveConversation(
            send_bytes,
            send_text,
            model=model,
            work=work,
            turn_judge=judge,
            copy=copy,
            api_key=api_key,
            addressee_judge=None,
        )

    return make


async def load_judge() -> "Judge | None":
    """Smart Turn, loaded once in a thread (the first time it downloads 8.7 MB, checked against its sha256)."""
    from cadence.local.gemini_live import load_turn_judge

    return await asyncio.to_thread(load_turn_judge)


async def read_cadence_control(conversation: Conversation, text: str) -> None:
    from cadence.local.server import handle_control

    await handle_control(conversation, text, test_controls=False)


def environment() -> dict[str, str]:
    return dict(os.environ)
