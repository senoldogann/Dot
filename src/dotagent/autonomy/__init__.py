"""How autonomous Dot is, measured from what its runs really did (item 2425): the scorecard of its tasks
(:mod:`dotagent.autonomy.scorecard`), read from the store (:mod:`dotagent.store.autonomy`), and the record of a run's
changes taken back (:mod:`dotagent.autonomy.reverts`)."""

from typing import Literal

# The event of a run whose file changes were taken back: by ``dotx undo --apply`` (``undo``), the run page's Undo of
# one file (``undo_file``) or a rewind that takes the files back (``rewind``). Its data: ``how`` and the ``paths``.
REVERTED_EVENT: str = "run_reverted"

type RevertWay = Literal["undo", "undo_file", "rewind"]
