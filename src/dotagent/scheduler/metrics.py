"""The nightly pass of the daily numbers (item 2304, :mod:`dotagent.store.daily`): each whole day not kept yet is read
from the store and kept in its table and, first, in the file beside the database's copies, which a fresh start leaves;
a table that is empty takes that file's days back before anything is read."""

import asyncio
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

from dotagent.config import StoreConfig
from dotagent.core.logs import get_logger
from dotagent.store.backup import backup_folder
from dotagent.store.daily import METRICS_FILE, DailyMetric, append_metrics, as_day, days_due, read_metrics
from dotagent.store.db import Store

log = get_logger(__name__)


def metrics_path(config: StoreConfig) -> Path:
    """Where the daily numbers are kept beside the database's copies (``[store] backup_dir``)."""
    return backup_folder(config) / METRICS_FILE


async def roll_up(store: Store, path: Path, zone: ZoneInfo, now: float) -> list[date]:
    """Keep the numbers of every whole day before ``now`` (local to ``zone``) that the table does not hold, in the file
    at ``path`` first and then in the table; a day the file got and the table did not is read and added again, and the
    file's newest line for it is what counts. Returns the days kept."""
    last: str | None = await store.last_metrics_day()
    if last is None:
        kept: tuple[DailyMetric, ...] = await asyncio.to_thread(read_metrics, path)
        if kept:
            await store.restore_metrics(kept)
            last = await store.last_metrics_day()
            log.info("daily_metrics_restored", path=str(path), rows=len(kept), through=last)
    due: list[date] = days_due(None if last is None else as_day(last), await store.first_activity_at(), now, zone)
    for day in due:
        rows: tuple[DailyMetric, ...] = await store.day_metrics(day, zone, now)
        await asyncio.to_thread(append_metrics, path, rows)
        await store.put_day_metrics(day.isoformat(), rows)
    if due:
        log.info("daily_metrics_kept", days=[day.isoformat() for day in due], path=str(path))
    return due
