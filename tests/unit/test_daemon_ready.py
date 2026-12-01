"""How long a start of the daemon takes to serve (item 2303): its server tells once it takes requests, and the
``daemon_ready`` event of Dot itself keeps the seconds since Dot's code began in the process."""

import asyncio
import socket
from pathlib import Path

from fastapi import FastAPI

from dotagent.events import DAEMON_READY_EVENT, SYSTEM_RUN_ID, EventBus
from dotagent.server import daemon
from dotagent.server.daemon import ReadyServer, bind_listener, serving_config
from dotagent.store.db import Store


async def test_the_server_tells_it_is_ready_once_it_takes_requests() -> None:
    told: list[bool] = []
    server: ReadyServer

    async def ready() -> None:
        # The server takes requests by now: a connection is accepted.
        _reader, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.close()
        await writer.wait_closed()
        told.append(server.started)
        server.should_exit = True

    listener: socket.socket = bind_listener("127.0.0.1", 0)
    port: int = listener.getsockname()[1]
    server = ReadyServer(serving_config(FastAPI()), asyncio.Event(), ready)
    try:
        async with asyncio.timeout(20):
            await server.serve(sockets=[listener])
    finally:
        listener.close()
    assert told == [True]


async def test_a_ready_start_is_kept_with_its_seconds(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.sqlite3", tmp_path / "images")
    try:
        await daemon._tell_ready(EventBus(store), True)
        (ready,) = await store.events_of_kind(SYSTEM_RUN_ID, DAEMON_READY_EVENT, 5)
        seconds: object = ready.data["seconds"]
        assert isinstance(seconds, float) and seconds > 0
        assert ready.data["unclean"] is True
    finally:
        await store.close()
