"""Where each program Dot updates stands, as the rows of ``dotx doctor`` and ``dotx updates`` say it (item 2488), with
no I/O."""

from datetime import datetime
from zoneinfo import ZoneInfo

from dotagent.config import UpdatesConfig
from dotagent.core.types import FrozenModel
from dotagent.updates.plan import PROGRAMS, Program
from dotagent.updates.state import PinnedPackage, ProgramRecord, UpdatesState


class UpdateRow(FrozenModel):
    """A row: its name, whether it is in order, and what it says."""

    name: str
    ok: bool
    detail: str


def _program(record: ProgramRecord) -> Program:
    return next(program for program in PROGRAMS if program.id == record.check.program)


def _newer_words(config: UpdatesConfig) -> str:
    if not config.auto:
        return "[updates] auto is off, so Dot only reports it"
    return "Dot installs it once no task works"


def program_row(record: ProgramRecord, config: UpdatesConfig) -> UpdateRow:
    """The row of one program: its version and what Dot does about the newest, and what its last update did."""
    check = record.check
    name: str = f"{_program(record).name.lower()} update"
    detail: str
    match check.state:
        case "not_installed":
            detail = check.why
        case "up_to_date":
            detail = f"{check.installed}, the newest ({check.path})"
        case "newer":
            detail = f"{check.installed}; {check.newest} is out: {_newer_words(config)} ({check.path})"
        case _:
            detail = f"{check.installed or 'version unknown'}: {check.why} ({check.path or 'not found'})"
    if record.last:
        detail = f"{detail}. Last: {record.last}"
    return UpdateRow(name=name, ok=check.state not in ("check_failed", "failed_before"), detail=detail)


def _pinned_words(row: PinnedPackage) -> str:
    if row.newest == "":
        return f"{row.name} {row.pinned} ({row.why})"
    return f"{row.name} {row.pinned} ({row.newest} is out)"


def pinned_row(pinned: list[PinnedPackage]) -> UpdateRow:
    """The row of the packages Dot pins and does not update itself: those with a newer release and those whose newest
    could not be read are named, the others counted."""
    named: list[PinnedPackage] = [row for row in pinned if row.newest != row.pinned]
    behind: int = sum(1 for row in named if row.newest != "")
    words: str = "; ".join(_pinned_words(row) for row in named)
    return UpdateRow(
        name="pinned packages",
        ok=all(row.newest != "" for row in pinned),
        detail=(
            f"{behind} of {len(pinned)} have a newer release; Dot does not update them itself: the catalogue's are "
            "pinned so a new release reaches this Mac only once it was read (scripts/catalogue_versions.py), "
            f"web-research comes with a Dot update. {words}"
        ).strip(),
    )


def update_rows(state: UpdatesState | None, config: UpdatesConfig, zone: ZoneInfo) -> list[UpdateRow]:
    """The rows of ``state`` (``None``: no check yet), with when it was checked."""
    if config.time == "off":
        return [UpdateRow(name="updates", ok=True, detail="[updates] time is off: Dot checks no program")]
    if state is None:
        return [
            UpdateRow(
                name="updates",
                ok=True,
                detail=f"not checked yet: the daemon checks each day at {config.time}; dotx updates checks now",
            )
        ]
    checked: str = datetime.fromtimestamp(state.checked_at, zone).strftime("%Y-%m-%d %H:%M")
    return [
        UpdateRow(name="updates", ok=True, detail=f"checked {checked}; next at {config.time}"),
        *(program_row(record, config) for record in state.programs),
        pinned_row(state.pinned),
    ]
