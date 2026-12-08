"""What the recovery of a run and a queue reads of a run's state: how a page shows a run whose end is decided, and why a
chat's queue is held after a cut-off. Each function is pure. The store writes the moves of a run and of an objective
itself, only while the row is still in the state the move leaves, so a second writer finds the move already made and
does not make it again."""

from typing import Literal

from dotagent.store.models import WORKING_STATUSES, RunStatus

# Why a chat's queue is held. ``crash`` is released when the run that goes on from the cut-off ends done.
# ``owner`` waits until the owner resumes the queue.
HoldReason = Literal["owner", "crash"]


def shown_status(status: RunStatus, pending_end: bool) -> RunStatus:
    """The status a page shows. A run whose end the store refused is ``ending`` even while the row still says it
    works, so the page does not show a run that has already stopped as running."""
    if pending_end and status in WORKING_STATUSES:
        return "ending"
    return status


def hold_reason_for_cutoff(cut: str | None) -> HoldReason | None:
    """Whether the queue of a chat whose newest run ended as ``cut`` is held when the daemon starts, and why.

    ``None``: a clean shutdown. The run that goes on from it drains the queue when it ends done, so the queue is not
    held. ``crash``: the daemon or the command died. The queue stays held while that run is resumed, and opens when
    the resumed run ends done. ``owner``: the run failed, was stopped, or ended some other way. The owner resumes it.
    """
    if cut == "daemon_shutdown":
        return None
    if cut in ("daemon_restarted", "process_ended", "process_died"):
        return "crash"
    return "owner"
