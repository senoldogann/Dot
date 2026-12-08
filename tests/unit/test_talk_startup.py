"""A Talk session whose startup is cancelled closes its conversation (item 2735): Cadence opens its HTTP session before
its socket, so a startup that is cancelled before the session is up (the page left, the daemon stopping) must close it
as a session that ran does. A startup that raises is closed by ``_failed_to_start`` (item 2704); a cancellation raises
no ``Exception``, which that handler catches, so it needs the one cleanup scope around the whole session.

The conversation and the socket are the two things a session is given: the code under test is ``serve_talk`` and
``_talk``, run here as the daemon runs them, with a conversation that holds a resource open and says when it is closed.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable

import pytest
from starlette.websockets import WebSocketState

from dotagent.voice.talk_chat import NoChat
from dotagent.voice.talk_session import (
    Conversation,
    ConversationFactory,
    SendBytes,
    SendText,
    TalkLimits,
    Work,
    serve_talk,
)
from dotagent.voice.talk_tickets import Tickets
from dotagent.voice.talk_words import TURKISH


class FakeSocket:
    """The daemon's side of the socket: a ticket as the first message, and nothing after it."""

    def __init__(self, ticket: str) -> None:
        self._ticket: str = ticket
        self._first: bool = True
        self.sent: list[str] = []
        self.closed: bool = False
        self.client_state: WebSocketState = WebSocketState.CONNECTED
        self.application_state: WebSocketState = WebSocketState.CONNECTED

    async def accept(self) -> None:
        pass

    async def receive(self) -> dict[str, object]:
        if self._first:
            self._first = False
            return {"type": "websocket.receive", "text": self._ticket}
        await asyncio.sleep(60)
        raise AssertionError("a session reads nothing after its ticket here")

    async def send_text(self, data: str) -> None:
        self.sent.append(data)

    async def send_bytes(self, data: bytes) -> None:
        pass

    async def close(self, code: int = 1000, reason: str = "") -> None:
        self.closed = True


class PartlyOpen:
    """A conversation whose startup holds a resource open, as Cadence's holds an aiohttp session from before its
    socket: ``aclose`` is the one thing that lets it go. Its startup stays open until the serving task is
    cancelled."""

    def __init__(self) -> None:
        self.started: asyncio.Event = asyncio.Event()
        self.closed: bool = False

    async def start(self) -> None:
        self.started.set()
        await asyncio.sleep(60)

    async def feed_mic(self, pcm: bytes) -> None:
        pass

    async def say(self, text: str) -> int:
        return 0

    async def aclose(self) -> None:
        self.closed = True


class NoBridge:
    """The work of a session that never got as far as a run."""

    open_calls: int = 0
    chat: NoChat = NoChat()

    async def work(self, request: str, on_status: Callable[[str], Awaitable[None]] | None) -> str:
        raise AssertionError("a startup that failed calls no work")


async def _serving(conversation: PartlyOpen) -> tuple[asyncio.Task[None], FakeSocket]:
    """``serve_talk`` on a fresh ticket, as the daemon's socket route runs it, with ``conversation`` its own."""
    tickets: Tickets = Tickets()
    ticket: str | None = await tickets.issue("chat-1", time.time())
    assert ticket is not None
    socket: FakeSocket = FakeSocket(ticket)

    async def factory() -> ConversationFactory:
        def make(send_bytes: SendBytes, send_text: SendText, work: Work) -> Conversation:
            return conversation

        return make

    async def read_control(read: Conversation, text: str) -> None:
        raise AssertionError("a startup that failed reads no control")

    bridge: NoBridge = NoBridge()
    serving: asyncio.Task[None] = asyncio.create_task(
        serve_talk(
            socket,  # type: ignore[arg-type] # the socket Starlette hands serve_talk, faked for the test
            tickets,
            factory,
            read_control,
            lambda thread_id: bridge,  # type: ignore[arg-type,return-value] # the bridge of a session that never runs
            TURKISH,
            TalkLimits(idle_s=60, most_s=120),
            lambda: True,
        )
    )
    return serving, socket


async def test_a_cancelled_startup_closes_the_conversation_it_opened() -> None:
    conversation: PartlyOpen = PartlyOpen()
    serving, _ = await _serving(conversation)
    async with asyncio.timeout(5):
        await conversation.started.wait()
    serving.cancel()
    with pytest.raises(asyncio.CancelledError):
        await serving
    assert conversation.closed
