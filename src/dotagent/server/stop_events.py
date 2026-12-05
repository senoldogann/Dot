"""The origin recorded when a person stops a run."""

from collections.abc import Sequence

from starlette.requests import Request

from dotagent.events import EventBus
from dotagent.server.guard import from_a_phone


def stop_channel(request: Request) -> str:
    """Where the stop request came from, using the phone key or browser headers."""
    if from_a_phone(request.scope):
        return "phone"
    if request.headers.get("origin") or request.headers.get("sec-fetch-site"):
        return "web"
    return "api"


async def record_stopped(bus: EventBus, run_ids: Sequence[str], channel: str) -> None:
    """Record the channel that stopped each run."""
    for run_id in run_ids:
        await bus.emit(run_id, "stopped_from", {"channel": channel}, True)
