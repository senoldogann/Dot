"""The owner's end of a ``wait_until`` at work (item 2754): the X on a "Waiting for a condition" row ends the wait at
once, and the tool tells the model to treat the condition as met and go on. The run is not stopped.

A wait registers here for as long as it runs; ``POST /runs/{run_id}/wait/end`` ends the waits of that run. Only waits
of this process are known: a ``dotx`` run's wait is ended by nothing but its own condition, as no other process steers
it."""

import asyncio


class WaitEnds:
    """The waits at work in this process, by run: each an event the owner's end sets."""

    def __init__(self) -> None:
        self._waits: dict[str, set[asyncio.Event]] = {}

    def begin(self, run_id: str) -> asyncio.Event:
        """Register a wait of ``run_id`` and return the event the owner's end sets."""
        ended: asyncio.Event = asyncio.Event()
        self._waits.setdefault(run_id, set()).add(ended)
        return ended

    def finish(self, run_id: str, ended: asyncio.Event) -> None:
        """Forget a wait that came back, however it did."""
        waits: set[asyncio.Event] | None = self._waits.get(run_id)
        if waits is None:
            return
        waits.discard(ended)
        if not waits:
            del self._waits[run_id]

    def waiting(self, run_id: str) -> bool:
        """Whether a wait of ``run_id`` is at work."""
        return run_id in self._waits

    def end(self, run_id: str) -> int:
        """End every wait of ``run_id``; returns how many there were."""
        waits: set[asyncio.Event] = self._waits.get(run_id, set())
        for ended in waits:
            ended.set()
        return len(waits)
