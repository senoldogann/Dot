"""Talk owns its two waiters, but not the run it follows."""

import asyncio
from contextlib import suppress
from pathlib import Path
from unittest.mock import Mock

import pytest

from dotagent.agent.manager import RunManager
from dotagent.events import Subscription
from dotagent.store.db import Store
from dotagent.store.models import EventRecord, RunRecord
from dotagent.voice.talk_bridge import TalkBridge
from dotagent.voice.talk_words import ENGLISH


class _Queue(asyncio.Queue[EventRecord]):
    def __init__(self) -> None:
        super().__init__()
        self.listening = asyncio.Event()
        self.closed = asyncio.Event()
        self.reader: asyncio.Task[object] | None = None

    async def get(self) -> EventRecord:
        self.reader = asyncio.current_task()
        self.listening.set()
        try:
            return await super().get()
        finally:
            # Cleanup can suspend. Merely requesting cancellation is not enough.
            await asyncio.sleep(0)
            self.closed.set()


@pytest.mark.parametrize("disconnect", [True, False], ids=["call-cancelled", "run-ended"])
async def test_talk_awaits_its_waiters_before_detaching(disconnect: bool, tmp_path: Path) -> None:
    finished = asyncio.Event()
    wait_closed = asyncio.Event()
    run: RunRecord = Mock(spec=RunRecord)

    async def wait(_run_id: str) -> RunRecord:
        try:
            await finished.wait()
            return run
        finally:
            await asyncio.sleep(0)
            wait_closed.set()

    manager = Mock(spec=RunManager, wait=wait)
    feed = Subscription("run", None)
    queue = _Queue()
    feed.queue = queue
    bridge = TalkBridge(manager, Mock(spec=Store), Mock(), "chat", ENGLISH, 100, tmp_path)
    following = asyncio.create_task(bridge._follow("run", feed, None, 0.0))
    try:
        async with asyncio.timeout(1):
            await queue.listening.wait()
            if disconnect:
                following.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await following
                assert not finished.is_set()
                manager.stop.assert_not_called()
            else:
                finished.set()
                assert await following is run
            assert queue.closed.is_set()
            assert wait_closed.is_set()
    finally:
        if queue.reader is not None:
            queue.reader.cancel()
            with suppress(asyncio.CancelledError):
                await queue.reader
