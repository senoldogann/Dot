"""The pace a scope's rate limit puts on requests (item 2398): a token bucket per host, the count of what was sent,
and a host that refused a request waiting longer without one more. The clock is the test's, so nothing sleeps."""

from dotagent.web.limits import Requests


class _Clock:
    """A clock that only moves when something waits, and remembers how long."""

    def __init__(self) -> None:
        self.now: float = 0.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


async def test_two_requests_to_one_host_are_a_token_apart() -> None:
    clock = _Clock()
    requests = Requests(4.0, now=clock, sleep=clock.sleep)
    await requests.wait("acme.com")
    assert clock.slept == []
    await requests.wait("acme.com")
    assert clock.slept == [0.25]
    # Another host has its own token: the last request of one host does not hold the next host back.
    await requests.wait("other.acme.com")
    assert clock.slept == [0.25]
    assert dict(requests.counts()) == {"acme.com": 2, "other.acme.com": 1}
    assert requests.total() == 3


async def test_without_a_limit_nothing_waits_and_every_request_is_counted() -> None:
    clock = _Clock()
    requests = Requests(0.0, now=clock, sleep=clock.sleep)
    for _ in range(3):
        await requests.wait("acme.com")
    assert clock.slept == []
    assert requests.rps == 0.0
    assert requests.total() == 3


async def test_a_refusal_slows_the_host_and_sends_nothing() -> None:
    clock = _Clock()
    requests = Requests(2.0, now=clock, sleep=clock.sleep)
    await requests.wait("acme.com")
    requests.slow("acme.com")
    # Slowing sends no request of its own: the count is what went out, and nothing did.
    assert requests.total() == 1
    await requests.wait("acme.com")
    # The next request is the one that waits: the token that was due, and what the 429 added.
    assert clock.slept == [2.5]
    await requests.wait("acme.com")
    # Then the token alone again.
    assert clock.slept == [2.5, 0.5]


async def test_a_slow_host_does_not_slow_another_one() -> None:
    clock = _Clock()
    requests = Requests(2.0, now=clock, sleep=clock.sleep)
    await requests.wait("acme.com")
    requests.slow("acme.com")
    await requests.wait("other.acme.com")
    assert clock.slept == []


async def test_a_host_that_keeps_refusing_waits_longer_but_not_forever() -> None:
    clock = _Clock()
    requests = Requests(1.0, now=clock, sleep=clock.sleep)
    await requests.wait("acme.com")
    for _ in range(10):
        requests.slow("acme.com")
    await requests.wait("acme.com")
    # The token, and the minute the refusals grew to, waited for by the request that follows them.
    assert clock.slept == [61.0]
    await requests.wait("acme.com")
    assert clock.slept == [61.0, 1.0]
    assert requests.total() == 3


async def test_each_refusal_of_a_host_doubles_the_wait_of_the_request_after_it() -> None:
    # The way a scan meets them: a request, its 429, the next request; the wait grows with each refusal.
    clock = _Clock()
    requests = Requests(1.0, now=clock, sleep=clock.sleep)
    await requests.wait("acme.com")
    for _ in range(3):
        requests.slow("acme.com")
        await requests.wait("acme.com")
    assert clock.slept == [3.0, 5.0, 9.0]
    assert requests.total() == 4


async def test_a_refusal_slows_a_host_even_without_a_limit() -> None:
    # A scope that writes no rate limit (the default) still backs off after a 429 or a 403.
    clock = _Clock()
    requests = Requests(0.0, now=clock, sleep=clock.sleep)
    await requests.wait("acme.com")
    requests.slow("acme.com")
    await requests.wait("acme.com")
    await requests.wait("acme.com")
    assert clock.slept == [2.0]


async def test_an_answer_between_refusals_starts_the_wait_again() -> None:
    clock = _Clock()
    requests = Requests(1.0, now=clock, sleep=clock.sleep)
    await requests.wait("acme.com")
    requests.answered("acme.com", 429)
    await requests.wait("acme.com")
    requests.answered("acme.com", 200)
    requests.answered("acme.com", 403)
    await requests.wait("acme.com")
    assert clock.slept == [3.0, 3.0]
