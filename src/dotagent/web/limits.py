"""The pace a scope's rules put on a tool call's requests (item 2398): a token bucket per host, and the count of what
was sent.

A program writes how many requests a second it allows; a run that sends more is not testing, it is knocking. One
:class:`Requests` stands for the requests of one call: ``wait`` takes the host's token, sleeping until there is one, and
counts the request; ``slow`` lengthens the wait after a 429 or a 403 without sending anything, so a refusal costs time
rather than another request. ``rps`` at or below 0 sends without a pause but for a refusal's, and still counts.

The bucket holds one token, refilled at ``rps``: two requests of a host are at least ``1 / rps`` apart, whatever else
the call is doing, and the hosts keep their own buckets. It lives in this process and holds nothing on disk.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable, Mapping

# How long one refused request adds to the next: a 429 or a 403 says the target is at its limit, and a rule it wrote is
# kept rather than tested harder. It doubles while the refusals go on, up to the most.
_FIRST_PENALTY_S: float = 2.0
_MOST_PENALTY_S: float = 60.0


class Requests:
    """The requests one tool call sends under a scope's rules: paced, counted, and slower after a refusal."""

    def __init__(
        self,
        rps: float,
        *,
        now: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._rps: float = max(0.0, rps)
        self._now: Callable[[], float] = now
        self._sleep: Callable[[float], Awaitable[None]] = sleep
        self._ready: dict[str, float] = {}
        # What the next request of a host waits for its refusals, and the last such wait, which the next refusal
        # doubles: a host that refuses request after request waits longer each time, up to the most.
        self._penalty: dict[str, float] = {}
        self._last_penalty: dict[str, float] = {}
        self._counts: dict[str, int] = {}

    @property
    def rps(self) -> float:
        """The requests a second one host may answer; 0.0 for no pause."""
        return self._rps

    async def wait(self, host: str) -> None:
        """Take the token the next request to ``host`` needs, waiting for it, and count the request."""
        self._counts[host] = self._counts.get(host, 0) + 1
        # Without a limit there is no token to wait for, but a refusal still costs the next request its time.
        interval: float = 1.0 / self._rps if self._rps > 0 else 0.0
        now: float = self._now()
        ready: float = max(now, self._ready.get(host, now))
        # What a 429 or a 403 added is waited for by this request, once: a refusal costs the next request its time,
        # not the one after it, and the slot left behind is the token's alone.
        penalty: float = self._penalty.pop(host, 0.0)
        delay: float = ready - now + penalty
        if delay > 0:
            await self._sleep(delay)
        self._ready[host] = now + delay + interval

    def slow(self, host: str) -> None:
        """The host answered 429 or 403: its next request waits longer, twice what the refusal before it cost, up to
        the most. Nothing is sent by this, and nothing counted."""
        penalty: float = min(_MOST_PENALTY_S, max(_FIRST_PENALTY_S, self._last_penalty.get(host, 0.0) * 2))
        self._last_penalty[host] = penalty
        self._penalty[host] = penalty

    def answered(self, host: str, status: int) -> None:
        """What ``host`` answered: a 429 or a 403 slows its next request (:meth:`slow`); any other answer ends the run
        of refusals, so a later one costs the first wait again rather than the last one doubled."""
        if status in {403, 429}:
            self.slow(host)
            return
        self._last_penalty.pop(host, None)

    def counts(self) -> Mapping[str, int]:
        """How many requests went to each host, by host."""
        return dict(sorted(self._counts.items()))

    def total(self) -> int:
        """How many requests were sent in all."""
        return sum(self._counts.values())
