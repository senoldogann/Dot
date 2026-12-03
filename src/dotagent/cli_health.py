"""``dotx health``: the health report of the last 24 hours (item 2486, :mod:`dotagent.health.report`), as the daemon
makes it each night at ``[health] report_time``, printed. It reads the database on a read-only connection and the log,
and keeps and tells nothing."""

import asyncio
import sys
import time
from zoneinfo import ZoneInfo

from dotagent.cli_commands import Command, HealthCommand
from dotagent.config import AppConfig, load_user_config
from dotagent.core.errors import InvalidValueError
from dotagent.core.paths import db_path, log_dir
from dotagent.health.night import report_of
from dotagent.health.report import HealthReport
from dotagent.repair.night import LOG_NAME
from dotagent.scheduler.timing import resolve_zone


async def cmd_health(command: HealthCommand) -> int:
    config: AppConfig = load_user_config()
    zone: ZoneInfo = await asyncio.to_thread(resolve_zone, config.scheduler.timezone)
    report: HealthReport = await asyncio.to_thread(report_of, db_path(), log_dir() / LOG_NAME, time.time(), zone)
    sys.stdout.write(report.text() + "\n")
    return 0


async def dispatch(command: Command) -> int:
    """Carry out one of this module's commands."""
    match command:
        case HealthCommand():
            return await cmd_health(command)
        case _:
            raise InvalidValueError("not a command of this module", {"name": command.name})
