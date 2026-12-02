"""``dotx autonomy report``: the autonomy scorecard (item 2425) of the tasks of the last days, read from the store
(:mod:`dotagent.store.autonomy`). The database is only read."""

import asyncio
import sys
import time

from dotagent.autonomy.scorecard import RevertTrend, Scorecard, TaskOutcome, render_report, revert_trend, score
from dotagent.cli_commands import AutonomyReportCommand, Command
from dotagent.core.errors import InvalidValueError
from dotagent.core.paths import db_path
from dotagent.store.autonomy import first_revert_at, read_task_outcomes

_DAY_S: float = 86_400.0
# The trend compares the last seven days with the seven before, however few days the report covers.
_TREND_DAYS: int = 14


async def cmd_autonomy_report(command: AutonomyReportCommand) -> int:
    now: float = time.time()
    since: float = now - command.days * _DAY_S
    tasks: tuple[TaskOutcome, ...] = await asyncio.to_thread(
        read_task_outcomes, db_path(), now - max(command.days, _TREND_DAYS) * _DAY_S
    )
    card: Scorecard = score(tuple(task for task in tasks if task.created_at >= since))
    trend: RevertTrend = revert_trend(tasks, now)
    reverts_since: float | None = await asyncio.to_thread(first_revert_at, db_path())
    sys.stdout.write("\n".join(render_report(card, trend, command.days, reverts_since)) + "\n")
    return 0


async def dispatch(command: Command) -> int:
    """Carry out one of this module's commands."""
    match command:
        case AutonomyReportCommand():
            return await cmd_autonomy_report(command)
        case _:
            raise InvalidValueError("not a command of this module", {"name": command.name})
