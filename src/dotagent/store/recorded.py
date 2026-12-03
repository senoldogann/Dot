"""The record of one run as a replay reads it (item 2584): its row and the events of the kinds the trace reads, from the
database opened read-only. Nothing is written, and nothing is read past what the trace needs."""

import sqlite3
from collections.abc import Sequence
from contextlib import closing
from pathlib import Path

from dotagent.core.errors import NotFoundError, StoreError
from dotagent.core.jsonutil import parse_json_object
from dotagent.evals.recorded_run import READ_KINDS, RunHeader
from dotagent.store.endings import classify_ending
from dotagent.store.models import EventRecord, RunStatus

_BUSY_TIMEOUT_S: float = 10.0
_RUN_SQL: str = "SELECT id, model, mode, status, result, end_reason, source, parent_run_id FROM runs WHERE id = ?"


def _events_sql(kinds: Sequence[str]) -> str:
    marks: str = ", ".join("?" for _ in kinds)
    return f"SELECT id, run_id, ts, kind, data FROM events WHERE run_id = ? AND kind IN ({marks}) ORDER BY id"


def _connect(database: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True, timeout=_BUSY_TIMEOUT_S)


def _status(value: object) -> RunStatus:
    match value:
        case "queued" | "running" | "blocked" | "ending" | "done" | "failed" | "cancelled":
            return value
        case _:
            raise StoreError("a stored run status is not one Dot knows", {"status": repr(value)})


def read_recorded(database: Path, run_id: str) -> tuple[RunHeader, tuple[EventRecord, ...]]:
    """The row of the run ``run_id`` and its events of :data:`READ_KINDS`, oldest first. Read-only, blocking. Raises
    :class:`NotFoundError` when no such run is stored."""
    try:
        with closing(_connect(database)) as connection:
            row: tuple[object, ...] | None = connection.execute(_RUN_SQL, (run_id,)).fetchone()
            rows: list[tuple[object, ...]] = (
                [] if row is None else connection.execute(_events_sql(READ_KINDS), (run_id, *READ_KINDS)).fetchall()
            )
    except sqlite3.Error as error:
        raise StoreError(
            "the run's record could not be read", {"database": str(database), "run_id": run_id, "error": str(error)}
        ) from error
    if row is None:
        raise NotFoundError("no run of this id is stored", {"database": str(database), "run_id": run_id})
    run, model, mode, status, result, end_reason, source, parent = row
    header: RunHeader = RunHeader(
        id=str(run),
        model=str(model),
        mode=str(mode),
        status=str(status),
        ending=classify_ending(_status(status), str(result), None if end_reason is None else str(end_reason)),
        source=str(source),
        parent_run_id=None if parent is None else str(parent),
    )
    events: tuple[EventRecord, ...] = tuple(
        EventRecord(
            id=int(str(event_id)),
            run_id=str(owner),
            ts=float(str(ts)),
            kind=str(kind),
            data=parse_json_object(str(data), "event"),
        )
        for event_id, owner, ts, kind, data in rows
    )
    return header, events
