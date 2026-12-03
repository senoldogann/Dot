"""What the last check of the programs Dot updates found (item 2488), kept in ``<home>/updates/state.json``: the daemon
writes it after the day's check and after each update, ``dotx doctor`` reads it, so the doctor asks no registry."""

import os
from pathlib import Path

from pydantic import ValidationError

from dotagent.config import UpdatedProgram
from dotagent.core.errors import UpdateError
from dotagent.core.paths import updates_dir
from dotagent.core.types import FrozenModel
from dotagent.updates.plan import ProgramCheck

STATE_FILE: str = "state.json"


class ProgramRecord(FrozenModel):
    """A program's last check, the version whose check failed after an update (``""``: none; it is not tried again,
    a newer one is), and one line of what its last update did, with when (``0``: never)."""

    check: ProgramCheck
    failed_version: str
    last: str
    last_at: float


class PinnedPackage(FrozenModel):
    """A package Dot pins and does not update itself: its name, what uses it, the version pinned, the newest published
    (``""`` when it could not be read) and why it is pinned or why the newest was not read."""

    name: str
    used_by: str
    pinned: str
    newest: str
    why: str


class UpdatesState(FrozenModel):
    """When the programs were last checked, what was found for each, and the pinned packages."""

    checked_at: float
    programs: list[ProgramRecord]
    pinned: list[PinnedPackage]

    def record_of(self, program: UpdatedProgram) -> ProgramRecord | None:
        return next((record for record in self.programs if record.check.program == program), None)


def state_path() -> Path:
    return updates_dir() / STATE_FILE


def read_state(path: Path) -> UpdatesState | None:
    """The state at ``path``, ``None`` when no check has written it yet. Raises :class:`UpdateError` for a file that
    cannot be read as one."""
    try:
        body: bytes = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise UpdateError(
            "the state of Dot's updates cannot be read", {"path": str(path), "error": str(error)}
        ) from error
    try:
        return UpdatesState.model_validate_json(body)
    except ValidationError as error:
        raise UpdateError(
            "the state of Dot's updates is not in the shape Dot writes; delete it and the next check writes it again",
            {"path": str(path), "error": str(error)[:500]},
        ) from error


def write_state(path: Path, state: UpdatesState) -> None:
    """Write ``state`` to ``path`` whole or not at all (a file beside it, then renamed over it)."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    partial: Path = path.with_suffix(".partial")
    partial.write_text(state.model_dump_json(indent=2), encoding="utf-8")
    os.replace(partial, path)
