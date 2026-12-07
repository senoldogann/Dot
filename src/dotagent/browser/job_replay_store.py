"""Where schedules' recordings are kept (item 2742): ``<home>/job-replays/<schedule>/``, apart from the site actions
runs save (``<home>/site-actions``), so that no ``browser_action_save``, heal or ``browser_open`` listing reaches them.
A schedule's folder holds ``recording.json`` (:class:`dotagent.browser.job_replay.JobRecording`) and its action's
versions under ``actions/<site>/<name>/v<N>.json`` in the layout and with the writes of
:mod:`dotagent.browser.site_action_store`. ``recording.json`` is read, changed and written while the schedule's folder
is locked (``.lock``, an exclusive ``flock``), written whole under a hidden name and renamed into place, and opened
through no link. Deleting a schedule deletes its folder. Everything here blocks: callers run it off the event loop.
"""

import contextlib
import fcntl
import hashlib
import os
import shutil
from collections.abc import Callable, Iterator
from pathlib import Path

from pydantic import ValidationError

from dotagent.browser.job_replay import JobRecording, schedule_folder_name
from dotagent.browser.site_action_store import load_version, write_next
from dotagent.browser.site_actions import SiteAction
from dotagent.core.errors import ToolExecutionError
from dotagent.core.paths import dot_home

_MODE: int = 0o600
_NO_LINK: int = os.O_NOFOLLOW | os.O_CLOEXEC
_RECORDING: str = "recording.json"
_ACTIONS: str = "actions"
_MOST_BYTES: int = 1 << 16


def job_replays_dir() -> Path:
    return dot_home() / "job-replays"


def _folder(root: Path, schedule_id: str) -> Path:
    name: str | None = schedule_folder_name(schedule_id)
    if name is None:
        raise ToolExecutionError("a schedule's id names no folder a recording may be kept in", {"id": schedule_id[:80]})
    return root / name


def actions_root(root: Path, schedule_id: str) -> Path:
    """The folder a schedule's recorded action keeps its versions under, laid out as ``<home>/site-actions`` is."""
    return _folder(root, schedule_id) / _ACTIONS


@contextlib.contextmanager
def _locked(folder: Path) -> Iterator[None]:
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor: int = os.open(folder / ".lock", os.O_RDWR | os.O_CREAT | _NO_LINK, _MODE)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def _read(folder: Path, schedule_id: str) -> JobRecording | None:
    path: Path = folder / _RECORDING
    if not path.exists():
        return None
    try:
        descriptor: int = os.open(path, os.O_RDONLY | _NO_LINK)
        with os.fdopen(descriptor, "rb") as source:
            data: bytes = source.read(_MOST_BYTES + 1)
        if len(data) > _MOST_BYTES:
            raise ToolExecutionError("a schedule's recording is larger than one may be", {"path": str(path)})
        recording: JobRecording = JobRecording.model_validate_json(data)
    except (OSError, UnicodeDecodeError, ValidationError) as error:
        raise ToolExecutionError(
            f"the recording of the schedule {schedule_id} could not be read: {type(error).__name__}: {error}",
            {"path": str(path)},
        ) from error
    if recording.schedule_id != schedule_id:
        raise ToolExecutionError(
            "a schedule's recording names another schedule", {"path": str(path), "names": recording.schedule_id}
        )
    return recording


def read_recording(root: Path, schedule_id: str) -> JobRecording | None:
    """The schedule's recording, ``None`` when it has none."""
    folder: Path = _folder(root, schedule_id)
    if not folder.is_dir():
        return None
    with _locked(folder):
        return _read(folder, schedule_id)


def _write(folder: Path, recording: JobRecording) -> None:
    staged: Path = folder / f".{_RECORDING}.tmp"
    staged.unlink(missing_ok=True)
    descriptor: int = os.open(staged, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NO_LINK, _MODE)
    with os.fdopen(descriptor, "w", encoding="utf-8") as out:
        out.write(recording.model_dump_json(indent=2))
    staged.replace(folder / _RECORDING)


def change_recording(
    root: Path, schedule_id: str, change: Callable[[JobRecording | None], JobRecording | None]
) -> JobRecording | None:
    """Read the schedule's recording, hand it to ``change`` and write what it returns (``None``: nothing is written),
    all while the schedule's folder is locked, so that two runs ending at once cannot write over each other's move."""
    folder: Path = _folder(root, schedule_id)
    with _locked(folder):
        changed: JobRecording | None = change(_read(folder, schedule_id))
        if changed is not None:
            _write(folder, changed)
        return changed


def write_action(root: Path, schedule_id: str, action: SiteAction) -> tuple[SiteAction, str]:
    """``action`` written as the next version of the schedule's recorded action, and the digest of its file."""
    placed: SiteAction = write_next(actions_root(root, schedule_id), action)
    return placed, action_file_digest(root, schedule_id, placed.site, placed.name, placed.version)


def action_file_digest(root: Path, schedule_id: str, site: str, name: str, version: int) -> str:
    return hashlib.sha256(load_version(actions_root(root, schedule_id), site, name, version)[1]).hexdigest()


def bound_action(root: Path, schedule_id: str, site: str, name: str, version: int, digest: str) -> SiteAction | None:
    """Version ``version`` of the schedule's recorded action, exactly: ``None`` when its file's digest is not
    ``digest`` (changed since it was bound)."""
    action, data = load_version(actions_root(root, schedule_id), site, name, version)
    return action if hashlib.sha256(data).hexdigest() == digest else None


def forget_recordings(root: Path, schedule_id: str) -> None:
    """Delete everything recorded of the schedule, as it is deleted."""
    folder: Path = _folder(root, schedule_id)
    if folder.is_dir() and not folder.is_symlink():
        shutil.rmtree(folder)
