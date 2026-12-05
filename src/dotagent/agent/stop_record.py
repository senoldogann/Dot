"""Where a person's stop of a run came from (item 2619): an event on each run it stopped, so a stop sent over iMessage
can be told from one of the web UI or the phone, and counted."""

from collections.abc import Sequence
from typing import Literal

from dotagent.events import EventBus

STOPPED_FROM_EVENT: str = "stopped_from"

# ``imessage``: ``/stop`` or a stop word on the channel; ``phone``: the paired phone's Stop; ``web``: a Stop of the
# pages (a browser's request, the web UI or Dot.app); ``api``: any other client of the API.
type StopChannel = Literal["imessage", "phone", "web", "api"]


async def record_stopped(bus: EventBus, run_ids: Sequence[str], channel: StopChannel) -> None:
    """A ``stopped_from`` event with ``channel`` on each run of ``run_ids``, the runs the stop was asked of; nothing
    else goes in it."""
    for run_id in run_ids:
        await bus.emit(run_id, STOPPED_FROM_EVENT, {"channel": channel}, True)
