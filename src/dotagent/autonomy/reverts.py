"""The record of a run's file changes taken back (item 2425), the revert the autonomy scorecard counts: one
``run_reverted`` event on each run whose change to a path was taken back, the run that first changed it (a delegated
run's revert counts for the task that delegated it, :mod:`dotagent.store.autonomy`)."""

from collections.abc import Sequence

from dotagent.autonomy import REVERTED_EVENT, RevertWay
from dotagent.core.logs import get_logger
from dotagent.store.db import Store
from dotagent.undo.restore import UndoStep

log = get_logger(__name__)


def reverted_paths(steps: Sequence[UndoStep]) -> dict[str, list[str]]:
    """The paths taken back by ``steps``, by the run that first changed each, in the steps' order."""
    by_run: dict[str, list[str]] = {}
    for step in steps:
        by_run.setdefault(step.origin.run_id, []).append(step.path)
    return by_run


async def record_reverts(store: Store, steps: Sequence[UndoStep], how: RevertWay) -> None:
    """Record that ``steps`` were carried out: a ``run_reverted`` event on each run whose change they took back."""
    for run_id, paths in reverted_paths(steps).items():
        await store.add_event(run_id, REVERTED_EVENT, {"how": how, "paths": [*paths]})
        log.info("run_reverted_recorded", run_id=run_id, how=how, paths=len(paths))
