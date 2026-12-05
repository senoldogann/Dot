"""Who may open a Talk session (item 2652): a one-use ticket, and one session at a time.

A browser cannot put the API token on a WebSocket, so the page asks ``POST /api/voice/sessions`` (behind the token like
every route) for a ticket and sends it as the socket's first message, never in its address, where a proxy, a history
or a log could keep it. A ticket is 32 random bytes, good for one try within :data:`TICKET_S`, for one chat; only its
sha256 is held. The state moves by pure functions (:func:`issued`, :func:`redeemed`, :func:`ended`); :class:`Tickets`
holds it under one lock, so that issuing, expiry, use and the one session are one step each.
"""

import asyncio
import hashlib
import hmac
import secrets
from dataclasses import dataclass, replace
from typing import Literal

TICKET_S: float = 30.0
TICKET_BYTES: int = 32
# The longest first message read as a ticket: anything longer is not one.
TICKET_MAX_CHARS: int = 256

type Refused = Literal["talking", "unknown", "expired"]


@dataclass(frozen=True)
class Outstanding:
    """A ticket handed out and not used yet: its sha256, its chat and when it stops being good."""

    digest: str
    thread_id: str
    until: float


@dataclass(frozen=True)
class TicketState:
    """The one ticket out, if any, and the chat of the session that is open, if any."""

    ticket: Outstanding | None
    talking_in: str | None


EMPTY: TicketState = TicketState(ticket=None, talking_in=None)


@dataclass(frozen=True)
class Redeemed:
    """What a first message came to: the state after it, and the chat it opens or why it was refused."""

    state: TicketState
    thread_id: str | None
    refused: Refused | None


def digest_of(ticket: str) -> str:
    return hashlib.sha256(ticket.encode("utf-8", "surrogatepass")).hexdigest()


def issued(state: TicketState, digest: str, thread_id: str, now: float) -> TicketState | None:
    """The state with a new ticket for ``thread_id`` out, replacing an unused one (the owner pressed Talk again);
    ``None`` while a session is open, which a second one may not join."""
    if state.talking_in is not None:
        return None
    return TicketState(ticket=Outstanding(digest=digest, thread_id=thread_id, until=now + TICKET_S), talking_in=None)


def redeemed(state: TicketState, text: str, now: float) -> Redeemed:
    """A socket's first message ``text`` tried as the ticket: the ticket is used up by the try, right or wrong, and a
    right one in time opens its chat's session."""
    held: Outstanding | None = state.ticket
    spent: TicketState = replace(state, ticket=None)
    if state.talking_in is not None:
        return Redeemed(state=spent, thread_id=None, refused="talking")
    if held is None or len(text) > TICKET_MAX_CHARS or not hmac.compare_digest(held.digest, digest_of(text)):
        return Redeemed(state=spent, thread_id=None, refused="unknown")
    if now > held.until:
        return Redeemed(state=spent, thread_id=None, refused="expired")
    return Redeemed(state=TicketState(ticket=None, talking_in=held.thread_id), thread_id=held.thread_id, refused=None)


def ended(state: TicketState) -> TicketState:
    """The state once the open session ended."""
    return replace(state, talking_in=None)


class Tickets:
    """The daemon's tickets and its one Talk session, under one lock."""

    def __init__(self) -> None:
        self._state: TicketState = EMPTY
        self._lock: asyncio.Lock = asyncio.Lock()

    async def talking_in(self) -> str | None:
        async with self._lock:
            return self._state.talking_in

    async def issue(self, thread_id: str, now: float) -> str | None:
        """A new ticket for ``thread_id``; ``None`` while a session is open."""
        ticket: str = secrets.token_urlsafe(TICKET_BYTES)
        async with self._lock:
            after: TicketState | None = issued(self._state, digest_of(ticket), thread_id, now)
            if after is None:
                return None
            self._state = after
        return ticket

    async def redeem(self, text: str, now: float) -> Redeemed:
        async with self._lock:
            outcome: Redeemed = redeemed(self._state, text, now)
            self._state = outcome.state
        return outcome

    async def end(self) -> None:
        async with self._lock:
            self._state = ended(self._state)
