"""What the reviewer keeps (item 2428): one JSON file under ``DOT_HOME`` (``pr_review/state.json``) with, for each pull
request, the head it last reviewed, its rounds and the findings it posted. A file that is missing is a reviewer that
has reviewed nothing; one that does not read stops the pass (it is never taken for empty, which would review every
pull request again)."""

import os
import tempfile
from pathlib import Path

from pydantic import ValidationError

from dotagent.core.errors import StoreError
from dotagent.core.paths import dot_home
from dotagent.pr_review.model import PrRecord, ReviewState


def state_file() -> Path:
    """Where the reviewer's state is kept."""
    return dot_home() / "pr_review" / "state.json"


def load_state(path: Path) -> ReviewState:
    """The state kept at ``path``, empty when there is none. Blocking."""
    try:
        text: str = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ReviewState(records={})
    try:
        return ReviewState.model_validate_json(text)
    except ValidationError as error:
        raise StoreError(
            "the pull request reviewer's state does not read", {"path": str(path), "error": str(error)}
        ) from error


def save_state(path: Path, state: ReviewState) -> None:
    """Write ``state`` to ``path`` whole or not at all. Blocking."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".state-", suffix=".json")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(state.model_dump_json(indent=1))
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def with_record(state: ReviewState, record: PrRecord) -> ReviewState:
    """``state`` with ``record`` in place of the one of its pull request."""
    return ReviewState(records={**state.records, record.number: record})


def new_record(number: int) -> PrRecord:
    """The record of a pull request never reviewed."""
    return PrRecord(
        number=number,
        reviewed_head=None,
        rounds=0,
        heads=(),
        posted=(),
        failed_tries=0,
        failed_head=None,
        needs_human=False,
        status=None,
        diff_digest=None,
        held_by=None,
        unread_review=None,
    )
