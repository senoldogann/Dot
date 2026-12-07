"""Where a person's stop of a run came from (item 2619): an event on each run it stopped, so the stop can be counted."""

import sqlite3
from collections.abc import Sequence
from typing import Literal

from dotagent.core.errors import StoreError
from dotagent.core.logs import get_logger
from dotagent.events import EventBus

STOPPED_FROM_EVENT: str = "stopped_from"
log = get_logger(__name__)

# ``imessage``: ``/stop`` or a stop word on the channel; ``phone``: the paired phone's Stop; ``api``: any other client.
type StopChannel = Literal["imessage", "phone", "api"]


async def record_stopped(bus: EventBus, run_ids: Sequence[str], channel: StopChannel) -> None:
    """A ``stopped_from`` event with ``channel`` on each run of ``run_ids``, the runs the stop was asked of; nothing
    else goes in it. A failed event write is warned about but cannot turn a successful stop into an error response."""
    for run_id in run_ids:
        try:
            await bus.emit(run_id, STOPPED_FROM_EVENT, {"channel": channel}, True)
        except (StoreError, sqlite3.Error, OSError) as error:
            # The run is stopped already: the store refusing the event (a locked or full database, a disk error)
            # cannot undo that, so it is told in the log and the stop still answers as done (item 2668).
            log.warning(
                "stopped_from_write_failed",
                run_id=run_id,
                channel=channel,
                error_class=type(error).__name__,
                error_message=str(error),
            )
