"""What runs came to beside what they spent (item 2139): how many ended, how many of them ended done, which is the
verified end (a run whose act no later call was seen to hold ends ``failed``, item 2096), and their tokens, for all the
runs of a period and for each schedule's runs. The dollars are the route's to add, from the price list (item 1856)."""

import sqlite3
from contextlib import closing
from pathlib import Path

from dotagent.core.errors import StoreError
from dotagent.core.types import FrozenModel
from dotagent.llm.pricing import CostEstimate
from dotagent.store.costs import ROUTINE_RUNS

_BUSY_TIMEOUT_S: float = 5.0
# The runs begun in a period that have ended, with those of deleted chats the ledger keeps (item 1323).
_ENDED_SQL: str = (
    "SELECT COUNT(*), COALESCE(SUM(status = 'done'), 0), COALESCE(SUM(input_tokens + output_tokens), 0) FROM"
    " (SELECT status, input_tokens, output_tokens, created_at FROM runs UNION ALL"
    " SELECT status, input_tokens, output_tokens, created_at FROM run_ledger)"
    " WHERE created_at >= ? AND status IN ('done', 'failed', 'cancelled')"
)
_ROUTINES_SQL: str = (
    "SELECT schedule_id, COUNT(*), COALESCE(SUM(status = 'done'), 0), COALESCE(SUM(input_tokens + output_tokens), 0)"
    f" FROM {ROUTINE_RUNS} WHERE created_at >= ? AND status IN ('done', 'failed', 'cancelled') GROUP BY schedule_id"
)


class ResultCount(FrozenModel):
    """Runs begun in a period that have ended: how many, how many ended done (``verified``), and their tokens in and
    out."""

    runs: int
    verified: int
    tokens: int


class UsageResults(FrozenModel):
    """``GET /api/usage``'s results of the period (item 2139): the runs begun in it that have ended and those that ended
    done, their tokens and what all of them cost (failed ones too, so ``cost`` over ``verified`` is the cost of a
    verified result), the firings of schedules that started no run because their watched sources had not changed (item
    2138) and the tokens those would have spent at the routines' own mean."""

    runs: int
    verified: int
    tokens: int
    quiet: int
    saved_tokens: int
    cost: CostEstimate | None = None


class RoutineResults(FrozenModel):
    """A schedule's runs of a period (item 2139), as :class:`UsageResults` counts all of them."""

    schedule_id: str
    runs: int
    verified: int
    tokens: int
    quiet: int
    saved_tokens: int
    cost: CostEstimate | None = None


def saved_tokens(count: ResultCount, quiet: int) -> int:
    """The tokens ``quiet`` firings would have spent at the mean of the runs of ``count``; none without a run."""
    return 0 if count.runs == 0 else quiet * (count.tokens // count.runs)


def _read(database: Path, sql: str, since: float) -> list[tuple[object, ...]]:
    try:
        with closing(sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True, timeout=_BUSY_TIMEOUT_S)) as connection:
            return connection.execute(sql, (since,)).fetchall()
    except sqlite3.Error as error:
        raise StoreError(
            "the results of the runs could not be read", {"database": str(database), "error": str(error)}
        ) from error


def ended_since(database: Path, since: float) -> ResultCount:
    """The runs created since ``since`` that ended, read on a read-only connection. Blocking."""
    row: tuple[object, ...] = _read(database, _ENDED_SQL, since)[0]
    return ResultCount(runs=int(str(row[0])), verified=int(str(row[1])), tokens=int(str(row[2])))


def routines_since(database: Path, since: float) -> dict[str, ResultCount]:
    """The runs of each schedule created since ``since`` that ended, by the schedule's id. Blocking."""
    return {
        str(row[0]): ResultCount(runs=int(str(row[1])), verified=int(str(row[2])), tokens=int(str(row[3])))
        for row in _read(database, _ROUTINES_SQL, since)
    }
