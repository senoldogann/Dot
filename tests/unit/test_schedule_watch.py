"""The pure part of a schedule's watched sources (item 2138): which sources are taken, what a page's fingerprint reads,
and the decision, whose every way to wake comes before quiet."""

import httpx
import pytest

from dotagent.core.errors import InvalidValueError
from dotagent.scheduler.watch import (
    MOST_SOURCES,
    NO_STATE,
    Looked,
    WatchState,
    after_done,
    after_quiet,
    after_wake,
    decide,
    page_print,
    page_text,
    quiet_since,
    same_place,
    watch_sources,
)

A: str = "https://example.com/jobs"
B: str = "github"


def test_sources_are_trimmed_kept_once_and_checked() -> None:
    assert watch_sources([f" {A} ", A, "mail", B]) == (A, "mail", B)
    for bad in ("ftp://example.com", "https://user:pw@example.com/", "example.com", "https://", "https://a b.com/"):
        with pytest.raises(InvalidValueError):
            watch_sources([bad])
    with pytest.raises(InvalidValueError, match="at most"):
        watch_sources([f"https://example.com/{n}" for n in range(MOST_SOURCES + 1)])


def test_a_page_fingerprint_reads_the_visible_text() -> None:
    assert page_text("<p>Price&nbsp;<b>90</b></p><script>x=1</script><!-- c -->") == "Price 90"
    same: str = page_print("text/html", b"<p>A</p><script>t=1</script>")
    assert same == page_print("text/html; charset=utf-8", b"<div>A</div><script>t=2</script>")
    assert same != page_print("text/html", b"<p>B</p>")
    assert page_print("application/json", b'{"p":1}') != page_print("application/json", b'{"p": 1}')


def _seen(prints: dict[str, str], quiet: int) -> WatchState:
    return WatchState(prints=prints, quiet_in_row=quiet)


def test_every_way_to_wake_comes_before_quiet() -> None:
    sources: tuple[str, ...] = (A, B)
    state: WatchState = _seen({A: "1", B: "2"}, 0)
    assert decide(state, sources, Looked(prints={A: "1", B: "2"}, failed={}), 6).wake is False
    failed = decide(state, sources, Looked(prints={A: "1"}, failed={B: "no token"}), 6)
    assert (failed.wake, failed.why, failed.sources) == (True, "failed", (B,))
    first = decide(_seen({A: "1"}, 0), sources, Looked(prints={A: "1", B: "2"}, failed={}), 6)
    assert (first.why, first.sources) == ("first", (B,))
    changed = decide(state, sources, Looked(prints={A: "9", B: "2"}, failed={}), 6)
    assert (changed.why, changed.sources) == ("changed", (A,))
    assert decide(_seen({A: "1", B: "2"}, 5), sources, Looked(prints={A: "1", B: "2"}, failed={}), 6).why == "due"
    assert decide(state, sources, Looked(prints={A: "1", B: "2"}, failed={}), 1).why == "due"


def test_what_a_firing_read_is_kept_only_once_its_run_ended_done() -> None:
    sources: tuple[str, ...] = (A, B)
    woke: WatchState = after_wake(_seen({A: "1", B: "2"}, 3), sources, Looked(prints={A: "9"}, failed={B: "x"}))
    assert woke.prints == {A: "1", B: "2"} and woke.pending == {A: "9", B: "2"} and woke.quiet_in_row == 0
    assert after_done(woke).prints == {A: "9", B: "2"} and after_done(woke).pending is None
    assert after_done(NO_STATE) == NO_STATE


def test_quiet_firings_are_counted_for_a_month() -> None:
    state: WatchState = after_quiet(after_quiet(NO_STATE, 1_000.0), 40 * 86_400.0)
    assert state.quiet_in_row == 2
    assert state.quiet_at == (40 * 86_400.0,)
    assert quiet_since(state, 39 * 86_400.0) == 1


def test_a_redirect_is_followed_to_its_own_place_only() -> None:
    def url(text: str) -> httpx.URL:
        return httpx.URL(text)

    assert same_place(url("http://example.com/a"), url("https://example.com/b"))
    assert same_place(url("https://example.com:8443/a"), url("https://example.com/b"))
    assert not same_place(url("http://127.0.0.1/a"), url("https://127.0.0.1/b"))
    assert not same_place(url("https://example.com/a"), url("http://127.0.0.1/b"))
    assert same_place(url("http://127.0.0.1:8000/a"), url("http://127.0.0.1:8000/b"))
    assert not same_place(url("http://127.0.0.1:8000/a"), url("http://127.0.0.1:22/"))
    assert not same_place(url("http://192.168.1.5/a"), url("http://192.168.1.5:8080/"))
