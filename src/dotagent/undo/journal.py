"""Recording what the file tools of a run change.

Before ``write_file`` or ``edit_file`` changes a file, the run appends one line to its journal, and its first change to
a path keeps a copy of what was there. Layout below the undo dir: ``<run id>/journal.jsonl`` (one :class:`JournalEntry`
per line, in the order of the changes) and ``<run id>/backups/<seq>`` (the copies); folders are 0700 and files 0600.
The file tools of a run never run in parallel, so a journal has one writer at a time.
"""

import fcntl
import hashlib
import os
import shutil
import stat
import threading
import time
import unicodedata
from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from pydantic import ValidationError

from dotagent.core.errors import UndoError
from dotagent.core.held import read_regular
from dotagent.core.types import FrozenModel

JOURNAL_FILE: str = "journal.jsonl"
_BACKUPS_DIR: str = "backups"
_PRIVATE_DIR: int = 0o700
_PRIVATE_FILE: int = 0o600
# How far back from its end a journal is read at a time to find its last whole line.
_TAIL_BYTES: int = 4096
# How many journals' summaries are kept in memory (item 2495): those of the runs writing now, and a few more.
_SUMMARIES_KEPT: int = 64


class JournalTarget(FrozenModel):
    """Where a change is noted: the journal folder of the run, the tool that makes the change, and how much may be
    copied (``[agent] undo_max_file_bytes`` per file and ``undo_max_run_bytes`` per run)."""

    directory: Path
    tool: str
    max_file_bytes: int
    max_run_bytes: int


class JournalEntry(FrozenModel):
    """One change to one file, noted before it was made.

    ``existed``: something was at ``path``; ``mode`` holds its permission bits. ``backup``: ``backups/<seq>`` holds what
    was there; only the first change of the run to a path keeps a copy, and ``before`` is its SHA-256 and ``copied`` its
    size. ``skipped``: why the first change kept no copy of what was there. ``created_dirs``: the folders the change had
    to create, outermost first. ``after``: the SHA-256 of what the change writes, ``size`` its size in bytes.
    """

    seq: int
    ts: float
    tool: str
    path: str
    existed: bool
    mode: int | None
    backup: bool
    before: str | None
    copied: int
    skipped: str | None
    created_dirs: tuple[str, ...]
    after: str
    size: int


class JournalFolder(FrozenModel):
    """The journal of one run on disk: its folder, its size in bytes and when its last change was noted."""

    path: Path
    size: int
    changed_at: float


def run_journal(root: Path, run_id: str) -> Path:
    """The journal folder of the run ``run_id`` below the undo dir ``root``."""
    return root / run_id


def backup_path(directory: Path, seq: int) -> Path:
    """Where the copy kept by change ``seq`` of the journal in ``directory`` lies."""
    return directory / _BACKUPS_DIR / f"{seq:06d}"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_journal(directory: Path) -> list[JournalEntry]:
    """The changes noted in the journal folder ``directory``, in the order they were made; none when it holds no
    journal. A last line cut short (the disk filled as it was written) is left out: its change was never made, since a
    change is made only once its line is written whole (:func:`note_change`). Blocking."""
    journal: Path = directory / JOURNAL_FILE
    try:
        data: bytes = journal.read_bytes()
    except FileNotFoundError:
        return []
    except OSError as exc:
        raise UndoError("the journal cannot be read", {"journal": str(journal), "error": str(exc)}) from exc
    entries: list[JournalEntry] = []
    # What follows the last line break is nothing, or a line cut short.
    for number, line in enumerate(data.split(b"\n")[:-1], start=1):
        try:
            entries.append(JournalEntry.model_validate_json(line))
        except ValidationError as exc:
            raise UndoError(
                "a line of the journal cannot be read", {"journal": str(journal), "line": number, "error": str(exc)}
            ) from exc
    return entries


@dataclass(frozen=True, slots=True)
class _FileMark:
    """Which journal file a summary was taken of, and as what: its inode, its length and when it last changed."""

    inode: int
    length: int
    changed_ns: int


def _mark(status: os.stat_result) -> _FileMark:
    return _FileMark(inode=status.st_ino, length=status.st_size, changed_ns=status.st_mtime_ns)


@dataclass(frozen=True, slots=True)
class _Summary:
    """What noting the next change needs of a journal (item 2495): the journal file as its last change left it, how
    many changes it holds, the paths they changed and how many bytes their copies took."""

    mark: _FileMark | None
    count: int
    paths: frozenset[str]
    copied: int


_summaries: OrderedDict[Path, _Summary] = OrderedDict()
_summaries_lock: threading.Lock = threading.Lock()


def _summary_of(entries: Sequence[JournalEntry]) -> _Summary:
    return _Summary(
        mark=None,
        count=len(entries),
        paths=frozenset(entry.path for entry in entries),
        copied=sum(entry.copied for entry in entries),
    )


def _with_entry(summary: _Summary, entry: JournalEntry, mark: _FileMark) -> _Summary:
    return _Summary(
        mark=mark,
        count=summary.count + 1,
        paths=summary.paths | {entry.path},
        copied=summary.copied + entry.copied,
    )


def _summary(directory: Path) -> _Summary:
    """The summary of the journal in ``directory``: the one kept from its last change while the journal is still the
    file that change left, its inode, length and time of change the same, else read from the journal whole. Called
    with the journal locked (:func:`_note_locked`), so no other writer appends meanwhile. Blocking."""
    journal: Path = directory / JOURNAL_FILE
    try:
        now: _FileMark | None = _mark(journal.stat())
    except FileNotFoundError:
        now = None
    with _summaries_lock:
        kept: _Summary | None = _summaries.get(journal)
    if kept is not None and now is not None and kept.mark == now:
        return kept
    return _summary_of(read_journal(directory))


def _keep(journal: Path, summary: _Summary) -> None:
    with _summaries_lock:
        _summaries[journal] = summary
        _summaries.move_to_end(journal)
        while len(_summaries) > _SUMMARIES_KEPT:
            _summaries.popitem(last=False)


def note_change(target: JournalTarget, path: Path, data: bytes) -> JournalEntry:
    """Note in the journal of ``target`` that ``path`` is about to hold ``data``, with a copy of what is there when this
    is the first change of the run to the path. Called before the change, which must not be made when this fails.
    Blocking."""
    try:
        return _note_locked(target, path, data)
    except (OSError, UndoError) as exc:
        raise UndoError(
            "the file was not changed: the change could not be noted in the journal of dotx undo",
            {"path": str(path), "journal": str(target.directory), "error": str(exc)},
        ) from exc


def _note_locked(target: JournalTarget, path: Path, data: bytes) -> JournalEntry:
    """:func:`_note` with the journal locked (``flock``), so that two changes noted at once in one journal, by two
    threads or two processes, are numbered, copied and appended one after the other: the summary each reads is the
    journal the other left, never one taken between another's append and its mark."""
    target.directory.mkdir(mode=_PRIVATE_DIR, parents=True, exist_ok=True)
    descriptor: int = os.open(target.directory / JOURNAL_FILE, os.O_RDWR | os.O_CREAT, _PRIVATE_FILE)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        return _note(target, path, data)
    finally:
        os.close(descriptor)


def _note(target: JournalTarget, path: Path, data: bytes) -> JournalEntry:
    summary: _Summary = _summary(target.directory)
    seq: int = summary.count
    status: os.stat_result | None = _lstat(path)
    path = _as_held(path, status)
    first: bool = str(path) not in summary.paths
    skipped: str | None = None
    copy: bytes | None = None
    if first and status is not None:
        skipped = _why_no_copy(status, summary.copied, target)
        # Read with no link followed along the path, which is the one the tool was allowed to change (item 681): a link
        # a command put on it since would copy another file into the journal, which an undo writes back here.
        copy = read_regular(path) if skipped is None else None
    target.directory.mkdir(mode=_PRIVATE_DIR, parents=True, exist_ok=True)
    if copy is not None:
        backup: Path = backup_path(target.directory, seq)
        backup.parent.mkdir(mode=_PRIVATE_DIR, exist_ok=True)
        _write_private(backup, copy)
    entry: JournalEntry = JournalEntry(
        seq=seq,
        ts=time.time(),
        tool=target.tool,
        path=str(path),
        existed=status is not None,
        mode=stat.S_IMODE(status.st_mode) if status is not None else None,
        backup=copy is not None,
        before=digest(copy) if copy is not None else None,
        copied=len(copy) if copy is not None else 0,
        skipped=skipped,
        created_dirs=_missing_dirs(path),
        after=digest(data),
        size=len(data),
    )
    journal: Path = target.directory / JOURNAL_FILE
    _keep(journal, _with_entry(summary, entry, _append(journal, entry)))
    return entry


def _folded(name: str) -> str:
    """``name`` as this Mac's file system compares names: its letter case and its normalization do not tell two names
    apart."""
    return unicodedata.normalize("NFD", name).casefold()


def _as_held(path: Path, status: os.stat_result | None) -> Path:
    """``path`` with its last part spelt as its folder holds it, when a file is there (``status``): the file system
    keeps the case of a name but does not tell ``DOC.TXT`` from ``doc.txt``, so a file that two changes name two ways
    would have two histories in the journal and be taken back only to the first one's last change, not to what it was
    (item 561). The folders above are as the kernel names them already (:func:`dotagent.policy.paths.kernel_path`). The
    name found must be the same file, not another whose name folds the same (a volume may tell case); ``path`` as it is
    when none is, when it is spelt as held, or when the folder cannot be read. Blocking."""
    if status is None:
        return path
    folded: str = _folded(path.name)
    other: Path | None = None
    try:
        with os.scandir(path.parent) as held:
            for entry in held:
                if entry.name == path.name:
                    return path
                if _folded(entry.name) == folded and os.path.samestat(status, entry.stat(follow_symlinks=False)):
                    other = path.parent / entry.name
    except OSError:
        return path
    return path if other is None else other


def _lstat(path: Path) -> os.stat_result | None:
    """What is at ``path`` itself (a link is not followed), or None when nothing is."""
    try:
        return os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return None


def _why_no_copy(status: os.stat_result, used: int, target: JournalTarget) -> str | None:
    """Why what ``status`` describes is not copied when the run already copied ``used`` bytes; None when it is."""
    if not stat.S_ISREG(status.st_mode):
        return "it is not a regular file"
    if status.st_size > target.max_file_bytes:
        return f"it is larger than [agent] undo_max_file_bytes ({target.max_file_bytes} bytes)"
    if used + status.st_size > target.max_run_bytes:
        return f"the copies of the run would pass [agent] undo_max_run_bytes ({target.max_run_bytes} bytes)"
    return None


def _missing_dirs(path: Path) -> tuple[str, ...]:
    """The folders above ``path`` that do not exist yet, outermost first."""
    missing: list[str] = []
    for parent in path.parents:
        if os.path.lexists(parent):
            break
        missing.append(str(parent))
    return tuple(reversed(missing))


def _write_private(path: Path, data: bytes) -> None:
    descriptor: int = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, _PRIVATE_FILE)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(data)


def _append(journal: Path, entry: JournalEntry) -> _FileMark:
    """Add ``entry`` as the last line of ``journal``, once a last line cut short is dropped (:func:`read_journal`): the
    entry would run into it otherwise. Only the journal's end is read to find its last whole line. Returns the mark of
    the journal as it left it."""
    descriptor: int = os.open(journal, os.O_RDWR | os.O_CREAT, _PRIVATE_FILE)
    with os.fdopen(descriptor, "r+b") as stream:
        stream.seek(_whole_lines_end(stream))
        stream.truncate()
        stream.write(entry.model_dump_json().encode("utf-8") + b"\n")
        stream.flush()
        return _mark(os.fstat(stream.fileno()))


def _whole_lines_end(stream: BinaryIO) -> int:
    """Where the last whole line of ``stream`` ends: just past its last line break, or 0 when it has none."""
    position: int = stream.seek(0, os.SEEK_END)
    while position > 0:
        start: int = max(0, position - _TAIL_BYTES)
        stream.seek(start)
        found: int = stream.read(position - start).rfind(b"\n")
        if found >= 0:
            return start + found + 1
        position = start
    return 0


def list_journals(root: Path) -> list[JournalFolder]:
    """The journal folders below the undo dir ``root``; none when it does not exist. Blocking."""
    if not root.is_dir():
        return []
    return [_journal_folder(path) for path in sorted(root.iterdir()) if path.is_dir() and not path.is_symlink()]


def _journal_folder(path: Path) -> JournalFolder:
    journal: Path = path / JOURNAL_FILE
    noted: Path = journal if journal.is_file() else path
    size: int = sum(item.stat().st_size for item in path.rglob("*") if item.is_file())
    return JournalFolder(path=path, size=size, changed_at=noted.stat().st_mtime)


def remove_journals(folders: Sequence[JournalFolder]) -> None:
    """Delete ``folders`` with everything in them. Blocking."""
    for folder in folders:
        shutil.rmtree(folder.path)
