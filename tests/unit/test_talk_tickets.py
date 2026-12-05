"""Who may open a Talk session (item 2652): a ticket is good once, for 30 s, for one chat, and one session is open at a
time; the guard lets one WebSocket through, on its exact path, from a page of this Mac's own loopback address."""

from dotagent.server.guard import TALK_SOCKET_PATH, check_socket
from dotagent.voice.talk_tickets import (
    EMPTY,
    TICKET_MAX_CHARS,
    TICKET_S,
    TicketState,
    digest_of,
    ended,
    issued,
    redeemed,
)

PORT: int = 8420
HOST: str = f"127.0.0.1:{PORT}"
ORIGIN: str = f"http://127.0.0.1:{PORT}"


def _with_ticket(ticket: str, now: float) -> TicketState:
    after: TicketState | None = issued(EMPTY, digest_of(ticket), "chat-1", now)
    assert after is not None
    return after


def test_a_ticket_opens_its_chat_once() -> None:
    state: TicketState = _with_ticket("good", 100.0)
    first = redeemed(state, "good", 101.0)
    assert (first.thread_id, first.refused) == ("chat-1", None)
    assert first.state.talking_in == "chat-1"
    again = redeemed(ended(first.state), "good", 102.0)
    assert (again.thread_id, again.refused) == (None, "unknown")


def test_a_wrong_try_uses_the_ticket_up() -> None:
    state: TicketState = _with_ticket("good", 100.0)
    wrong = redeemed(state, "bad", 101.0)
    assert wrong.refused == "unknown"
    assert redeemed(wrong.state, "good", 102.0).refused == "unknown"


def test_a_late_or_oversized_ticket_is_refused() -> None:
    state: TicketState = _with_ticket("good", 100.0)
    assert redeemed(state, "good", 100.0 + TICKET_S + 1).refused == "expired"
    assert redeemed(state, "x" * (TICKET_MAX_CHARS + 1), 101.0).refused == "unknown"


def test_one_session_at_a_time() -> None:
    open_state: TicketState = redeemed(_with_ticket("good", 100.0), "good", 101.0).state
    assert issued(open_state, digest_of("second"), "chat-2", 102.0) is None
    assert issued(ended(open_state), digest_of("second"), "chat-2", 102.0) is not None


def test_a_new_ticket_replaces_an_unused_one() -> None:
    state: TicketState = _with_ticket("first", 100.0)
    replaced: TicketState | None = issued(state, digest_of("second"), "chat-2", 101.0)
    assert replaced is not None
    assert redeemed(replaced, "first", 102.0).refused == "unknown"


def test_the_guard_lets_the_talk_socket_through_from_this_macs_page_alone() -> None:
    assert check_socket(TALK_SOCKET_PATH, [HOST], [ORIGIN], PORT) is None
    assert check_socket(TALK_SOCKET_PATH, [f"localhost:{PORT}"], [f"http://localhost:{PORT}"], PORT) is None
    refused: list[tuple[str, list[str], list[str]]] = [
        ("/api/voice/other", [HOST], [ORIGIN]),
        (TALK_SOCKET_PATH, [HOST], []),
        (TALK_SOCKET_PATH, [HOST], ["null"]),
        (TALK_SOCKET_PATH, [HOST], ["https://evil.example"]),
        (TALK_SOCKET_PATH, [HOST], [ORIGIN, ORIGIN]),
        (TALK_SOCKET_PATH, ["mac.example.ts.net"], ["https://mac.example.ts.net"]),
        (TALK_SOCKET_PATH, [], [ORIGIN]),
        (TALK_SOCKET_PATH, [HOST, HOST], [ORIGIN]),
        (TALK_SOCKET_PATH, [HOST], [f"http://127.0.0.1:{PORT + 1}"]),
    ]
    for path, hosts, origins in refused:
        assert check_socket(path, hosts, origins, PORT) is not None, (path, hosts, origins)
