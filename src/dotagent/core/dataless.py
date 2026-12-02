"""Opening a file a cloud folder left dataless (item 2414). iCloud Drive's "Optimize Mac Storage" evicts a file it
holds, leaving a placeholder (``ls -lO`` shows ``dataless``) that is filled in when it is opened, unless the process's
materialization policy is off: then ``open`` fails with ``EDEADLK`` ("Resource deadlock avoided"). Dot's daemon runs
with that policy off, so a file it keeps in a folder the owner put in iCloud (``[store] backup_dir``) fails once iCloud
evicts it. :func:`materializing` turns the policy on for the calling thread while it runs, and puts back what it was."""

import ctypes
import sys
from collections.abc import Iterator
from contextlib import contextmanager

from dotagent.core.errors import DotError

# <sys/resource.h>
_IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES: int = 3
_IOPOL_SCOPE_THREAD: int = 1
IOPOL_MATERIALIZE_DATALESS_FILES_ON: int = 2


def materialize_policy() -> int:
    """The calling thread's materialization policy (``0`` default, ``1`` off, ``2`` on). macOS only."""
    libc: ctypes.CDLL = ctypes.CDLL(None, use_errno=True)
    value: int = libc.getiopolicy_np(_IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES, _IOPOL_SCOPE_THREAD)
    if value < 0:
        raise DotError("getiopolicy_np failed", {"errno": ctypes.get_errno()})
    return value


def set_materialize_policy(value: int) -> None:
    libc: ctypes.CDLL = ctypes.CDLL(None, use_errno=True)
    if libc.setiopolicy_np(_IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES, _IOPOL_SCOPE_THREAD, value) != 0:
        raise DotError("setiopolicy_np failed", {"policy": value, "errno": ctypes.get_errno()})


@contextmanager
def materializing() -> Iterator[None]:
    """While it runs, a dataless file the calling thread opens is downloaded rather than refused. Elsewhere than macOS
    there are no dataless files and it does nothing."""
    if sys.platform != "darwin":
        yield
        return
    before: int = materialize_policy()
    set_materialize_policy(IOPOL_MATERIALIZE_DATALESS_FILES_ON)
    try:
        yield
    finally:
        set_materialize_policy(before)
