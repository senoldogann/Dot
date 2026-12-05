"""A stopped run keeps where the stop came from."""

from pathlib import Path

from starlette.requests import Request

from dotagent.events import EventBus
from dotagent.server.guard import PHONE_STATE
from dotagent.server.stop_events import record_stopped, stop_channel
from dotagent.store.db import Store


def _request(headers: dict[str, str] | None = None, state: dict[str, str] | None = None) -> Request:
    return Request(
        {
            "type": "http",
            "headers": [(key.lower().encode(), value.encode()) for key, value in (headers or {}).items()],
            "state": state or {},
        }
    )


def test_stop_channel_uses_the_guarded_phone_identity_or_browser_headers() -> None:
    assert stop_channel(_request(state={PHONE_STATE: "phone_1"})) == "phone"
    assert stop_channel(_request({"origin": "https://dot.example"})) == "web"
    assert stop_channel(_request()) == "api"


async def test_stopped_from_is_persisted_on_each_stopped_run(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.sqlite3", tmp_path / "screenshots")
    try:
        bus: EventBus = EventBus(store)
        await record_stopped(bus, ("run_1", "run_2"), "imessage")
        for run_id in ("run_1", "run_2"):
            events = await store.list_events(run_id, 0, 10)
            assert [(event.kind, event.data) for event in events] == [("stopped_from", {"channel": "imessage"})]
    finally:
        await store.close()
