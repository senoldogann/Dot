"""Access (items 2622 and 2623): where every row of the page that says what Dot can reach stands, for the phone and the
web alike, from what the daemon holds and from what Dot Next last said iOS lets it reach.

Dot Next tells its permissions at ``PUT /api/phone/access`` (:class:`AccessReport`), each time it comes to the front,
when Access opens and after a permission question; :class:`AccessReports` keeps the newest of each phone in
``<home>/phone_access.json``. A report is words for the page and nothing else: no tool and no decision reads it, and
each ask to the phone reads the real permission from iOS (:mod:`dotagent.phone.asks`). :func:`access_view` is pure:
the route gathers the facts and hands them in. ``roadmap/2623.md`` holds the page, its words and its reviews.
"""

import asyncio
import json
from pathlib import Path
from typing import Literal

from pydantic import Field, ValidationError

from dotagent.core.errors import ConfigError
from dotagent.core.files import write_whole
from dotagent.core.logs import get_logger
from dotagent.core.types import FrozenModel
from dotagent.policy.types import ApprovalMode
from dotagent.store.models import BrowserMode

log = get_logger(__name__)

# What iOS lets Dot Next do with each, as the phone reads it without asking: EventKit's write-only access for the
# calendars, the Contacts framework's limited access, Core Location's reduced accuracy.
type CalendarsPermission = Literal["allowed", "write_only", "not_asked", "denied", "restricted"]
type RemindersPermission = Literal["allowed", "not_asked", "denied", "restricted"]
type ContactsPermission = Literal["allowed", "limited", "not_asked", "denied", "restricted"]
type LocationPermission = Literal["allowed", "approximate", "not_asked", "denied", "restricted"]
type PhonePermission = CalendarsPermission | ContactsPermission | LocationPermission

# A phone that has not told the Mac for this long is read as unknown: the owner may have changed iOS Settings since.
STALE_S: float = 7 * 86_400.0

type AccessRowId = Literal[
    "plugins",
    "memory",
    "asks",
    "mail",
    "calendar",
    "contacts",
    "passwords",
    "devices",
    "browser",
    "location",
]
# The state of a row, a key each client words (the catalogue of roadmap item 2623). ``mode`` carries the approval mode
# in the row's ``mode``; a count in its ``count``.
type AccessState = Literal[
    "added",
    "none",
    "notes",
    "mode",
    "free_mode",
    "accounts",
    "on_mac",
    "connected",
    "while_open",
    "write_only",
    "approximate",
    "limited",
    "connect",
    "off_in_settings",
    "restricted",
    "unknown",
    "no_phone",
    "items",
    "own_chrome",
    "your_chrome",
    "browser_off",
]


class AccessReport(FrozenModel):
    """The body of ``PUT /api/phone/access``: what iOS lets Dot Next reach now. It names no phone and no time: the
    phone is the key's, the time the daemon's."""

    calendars: CalendarsPermission
    contacts: ContactsPermission
    location: LocationPermission
    # What a Dot Next from before item 2713 also told, and a ``phone_access.json`` written then holds: nothing reads it
    # (``phone_reminder_add`` is gone), it is never written again, and a report without it is as good.
    reminders: RemindersPermission | None = Field(default=None, exclude=True)


class KeptReport(FrozenModel):
    """A phone's newest report and when the daemon took it (seconds since the epoch)."""

    report: AccessReport
    at: float


class KeptReports(FrozenModel):
    """``<home>/phone_access.json``: the newest report of each phone, by its id."""

    phones: dict[str, KeptReport]


class AccessFacts(FrozenModel):
    """What the daemon holds that the rows are made of, gathered by the route. ``report`` is the newest report of a
    paired phone, with that phone's name; ``None`` when no paired phone has told."""

    plugins: int
    notes: int
    to_check: int
    approvals: ApprovalMode
    free: bool
    accounts: int
    logins: int
    phones: int
    browser_enabled: bool
    browser_mode: BrowserMode
    report: KeptReport | None
    reported_by: str | None


class AccessRow(FrozenModel):
    """One row of Access: its state, the count the state words when it has one, the approval mode for ``mode``."""

    id: AccessRowId
    state: AccessState
    count: int | None
    mode: ApprovalMode | None


class PhoneToldView(FrozenModel):
    """Which phone's report the iPhone rows show, and when it came; ``stale`` once it is older than :data:`STALE_S`."""

    name: str
    at: float
    stale: bool


class AccessView(FrozenModel):
    """``GET /api/access``: every row in the page's order, how many notes about the owner wait for them to check
    (Memory's badge, item 2297), and whose report the iPhone rows are."""

    rows: tuple[AccessRow, ...]
    to_check: int
    phone: PhoneToldView | None


_PERMISSION_STATES: dict[str, AccessState] = {
    "write_only": "write_only",
    "limited": "limited",
    "approximate": "approximate",
    "not_asked": "connect",
    "denied": "off_in_settings",
    "restricted": "restricted",
}


def _row(row: AccessRowId, state: AccessState, count: int | None) -> AccessRow:
    return AccessRow(id=row, state=state, count=count, mode=None)


def _counted(row: AccessRowId, state: AccessState, count: int) -> AccessRow:
    return _row(row, state, count) if count > 0 else _row(row, "none", None)


def permission_state(permission: PhonePermission, allowed: AccessState) -> AccessState:
    """The row's state of what iOS lets Dot Next do: ``allowed`` (``connected``, or ``while_open`` for the location)
    when it is given, else the state that says what is given or what the owner can do."""
    return allowed if permission == "allowed" else _PERMISSION_STATES[permission]


def _phone_rows(facts: AccessFacts, now: float) -> dict[AccessRowId, AccessRow]:
    rows: tuple[AccessRowId, AccessRowId, AccessRowId] = ("calendar", "contacts", "location")
    if facts.phones == 0:
        return {row: _row(row, "no_phone", None) for row in rows}
    kept: KeptReport | None = facts.report
    if kept is None or now - kept.at > STALE_S:
        return {row: _row(row, "unknown", None) for row in rows}
    told: AccessReport = kept.report
    return {
        "calendar": _row("calendar", permission_state(told.calendars, "connected"), None),
        "contacts": _row("contacts", permission_state(told.contacts, "connected"), None),
        "location": _row("location", permission_state(told.location, "while_open"), None),
    }


def access_view(facts: AccessFacts, now: float) -> AccessView:
    """Every row of Access in the page's order (roadmap item 2623), from ``facts`` at ``now``. Pure."""
    asks: AccessRow = (
        _row("asks", "free_mode", None)
        if facts.free
        else AccessRow(id="asks", state="mode", count=None, mode=facts.approvals)
    )
    browser: AccessState = (
        "browser_off"
        if not facts.browser_enabled
        else "your_chrome"
        if facts.browser_mode == "attach"
        else "own_chrome"
    )
    phone: dict[AccessRowId, AccessRow] = _phone_rows(facts, now)
    rows: tuple[AccessRow, ...] = (
        _counted("plugins", "added", facts.plugins),
        _row("memory", "notes", facts.notes) if facts.notes > 0 else _row("memory", "none", None),
        asks,
        _row("mail", "accounts", facts.accounts) if facts.accounts > 0 else _row("mail", "on_mac", None),
        phone["calendar"],
        phone["contacts"],
        _counted("passwords", "items", facts.logins),
        _counted("devices", "added", facts.phones),
        _row("browser", browser, None),
        phone["location"],
    )
    told: PhoneToldView | None = (
        None
        if facts.report is None or facts.reported_by is None or facts.phones == 0
        else PhoneToldView(name=facts.reported_by, at=facts.report.at, stale=now - facts.report.at > STALE_S)
    )
    return AccessView(rows=rows, to_check=facts.to_check, phone=told)


def newest_report(kept: KeptReports, paired: dict[str, str]) -> tuple[KeptReport, str] | None:
    """The newest report of a phone still paired (``paired``: its id to its name), with the phone's name. Pure."""
    found: list[tuple[float, str]] = [(report.at, phone) for phone, report in kept.phones.items() if phone in paired]
    if not found:
        return None
    newest: str = max(found)[1]
    return kept.phones[newest], paired[newest]


class AccessReports:
    """The newest report of each phone, kept in ``path`` (written whole, readable by the owner only) and in memory.
    One per daemon."""

    def __init__(self, path: Path, kept: KeptReports) -> None:
        self._path: Path = path
        self._kept: KeptReports = kept
        self._lock: asyncio.Lock = asyncio.Lock()

    @classmethod
    def load(cls, path: Path) -> "AccessReports":
        """The reports of ``path``; none while it does not exist. A file that cannot be read is an error that names
        it: it holds nothing that cannot be told again, so deleting it is the fix."""
        if not path.exists():
            return cls(path, KeptReports(phones={}))
        try:
            kept: KeptReports = KeptReports.model_validate_json(path.read_text(encoding="utf-8"))
        except (OSError, ValidationError) as error:
            raise ConfigError(
                f"{path} cannot be read: delete it, and each phone tells it again when Dot Next opens",
                {"path": str(path), "error": str(error)},
            ) from error
        return cls(path, kept)

    def kept(self) -> KeptReports:
        return self._kept

    async def tell(self, phone_id: str, report: AccessReport, now: float, paired: frozenset[str]) -> None:
        """Keep ``report`` as ``phone_id``'s newest, and drop the reports of phones no longer ``paired``."""
        async with self._lock:
            phones: dict[str, KeptReport] = {
                phone: kept for phone, kept in self._kept.phones.items() if phone in paired and phone != phone_id
            }
            phones[phone_id] = KeptReport(report=report, at=now)
            updated: KeptReports = KeptReports(phones=phones)
            text: str = json.dumps(updated.model_dump(mode="json"), indent=2, sort_keys=True) + "\n"
            await asyncio.to_thread(write_whole, self._path, text)
            self._kept = updated
        log.info("phone_access_told", phone=phone_id, **report.model_dump())
