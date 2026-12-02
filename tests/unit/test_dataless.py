"""A file iCloud left dataless is opened (item 2414): Dot's daemon runs with the materialization policy off, under
which ``open`` of such a file fails with ``EDEADLK``; :func:`materializing` turns it on for the thread and puts it
back."""

import sys
import threading
from pathlib import Path

import pytest

from dotagent.core.dataless import (
    IOPOL_MATERIALIZE_DATALESS_FILES_ON,
    materialize_policy,
    materializing,
    set_materialize_policy,
)
from dotagent.store.daily import DailyMetric, append_metrics, read_metrics

_OFF: int = 1


def _in_thread_with_policy_off(work: list[int], path: Path) -> None:
    set_materialize_policy(_OFF)
    with materializing():
        work.append(materialize_policy())
    work.append(materialize_policy())
    append_metrics(path, [DailyMetric(day="2026-12-01", name="runs", dim="", value=1.0, n=1)])
    work.append(len(read_metrics(path)))
    work.append(materialize_policy())


@pytest.mark.skipif(sys.platform != "darwin", reason="dataless files are macOS's")
def test_materializing_turns_the_policy_on_and_puts_it_back(tmp_path: Path) -> None:
    seen: list[int] = []
    worker: threading.Thread = threading.Thread(target=_in_thread_with_policy_off, args=(seen, tmp_path / "m.jsonl"))
    worker.start()
    worker.join()
    assert seen == [IOPOL_MATERIALIZE_DATALESS_FILES_ON, _OFF, 1, _OFF]
