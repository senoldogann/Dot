"""A stopped run keeps where the stop came from (item 2619), and nothing else."""

from pathlib import Path

from starlette.requests import Request

from dotagent.agent.stop_record import STOPPED_FROM_EVENT, record_stopped
from dotagent.events import EventBus
from dotagent.server.guard import PHONE_STATE
from dotagent.server.stop_events import stop_channel
from dotagent.store.db import Store
from dotagent.store.models import EventRecord


def _request(headers: dict[str, str], state: dict[str, str]) -> Request:
    return Request(
        {"type": "http", "headers": [(key.encode(), value.encode()) for key, value in headers.items()], "state": state}
    )


def test_the_phones_key_a_browsers_headers_or_neither_name_where_a_stop_came_from() -> None:
    assert stop_channel(_request({"origin": "http://127.0.0.1:8420"}, {PHONE_STATE: "phone_1"})) == "phone"
    assert stop_channel(_request({"origin": "http://127.0.0.1:8420"}, {})) == "web"
    assert stop_channel(_request({"sec-fetch-site": "same-origin"}, {})) == "web"
    assert stop_channel(_request({}, {})) == "api"


async def test_each_stopped_run_keeps_one_event_with_the_channel_alone(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.sqlite3", tmp_path / "images")
    try:
        await record_stopped(EventBus(store), ("run_1", "run_2"), "imessage")
        for run_id in ("run_1", "run_2"):
            events: list[EventRecord] = await store.list_events(run_id, 0, 10)
            assert [(event.kind, event.data) for event in events] == [(STOPPED_FROM_EVENT, {"channel": "imessage"})]
    finally:
        await store.close()
