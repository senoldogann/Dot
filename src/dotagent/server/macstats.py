"""The Mac at a glance (item 2834): its processor load, memory and the disk Dot's home stands on, for the three rows
at the foot of the details panel (the web page and the iPhone app's This chat sheet). Read only, from what macOS itself
says (``top``, ``vm_stat`` and ``sysctl``, which every Mac has, so no library comes with it); the processor's load is
the average of a one-second sample, and the answer is kept for two seconds, so that several viewers cost one reading.

Nothing but numbers and the name of the volume leaves: no path of the Mac's, no process, no user."""

import asyncio
import os
import re
import shutil
import time
from collections.abc import Awaitable, Callable
from pathlib import Path

from pydantic import Field

from dotagent.core.errors import ServiceError
from dotagent.core.paths import dot_home
from dotagent.core.types import FrozenModel

# How long an answer is kept, and how long a reading may take (``top`` sleeps one second for its sample).
KEEP_S: float = 2.0
_READ_TIMEOUT_S: float = 10.0
_SAMPLE_S: int = 1
_PERCENT_MAX: float = 100.0

_TOP_CPU: re.Pattern[str] = re.compile(r"CPU usage:.*?([0-9]+(?:\.[0-9]+)?)% idle")
_VM_PAGE: re.Pattern[str] = re.compile(r"page size of ([0-9]+) bytes")
_VM_LINE: re.Pattern[str] = re.compile(r"^(Pages [a-z ()-]+?):\s+([0-9]+)\.?\s*$", re.MULTILINE)
# What macOS counts as used, as Activity Monitor does: the memory of apps, the wired and the compressed.
_VM_USED: tuple[str, ...] = ("Pages active", "Pages wired down", "Pages occupied by compressor")
_VOLUMES: Path = Path("/Volumes")
_DATA_VOLUME: Path = Path("/System/Volumes/Data")
_ROOT: Path = Path("/")
_FALLBACK_NAME: str = "Macintosh HD"


class MacStats(FrozenModel):
    """What ``GET /api/system/stats`` answers: the processor's load as a percent of all its cores, the memory in use and
    in all, and the free and the whole space of the volume Dot's home is on, named (the name, never a path)."""

    cpu_percent: float = Field(ge=0, le=100)
    memory_used_bytes: int = Field(ge=0)
    memory_total_bytes: int = Field(ge=0)
    disk_free_bytes: int = Field(ge=0)
    disk_total_bytes: int = Field(ge=0)
    volume: str


def cpu_percent_of(top_output: str) -> float:
    """The load, a percent, that the last ``CPU usage:`` line of ``top -l 2`` (its second sample: the first is the
    time since the Mac started) says: what is not idle."""
    idles: list[str] = _TOP_CPU.findall(top_output)
    if not idles:
        raise ServiceError("the processor's load could not be read", {})
    return round(min(max(_PERCENT_MAX - float(idles[-1]), 0.0), _PERCENT_MAX), 1)


def memory_used_of(vm_stat_output: str) -> int:
    """The bytes of memory in use that ``vm_stat`` says: active, wired and compressed pages, by its page size."""
    size: re.Match[str] | None = _VM_PAGE.search(vm_stat_output)
    if size is None:
        raise ServiceError("the memory in use could not be read", {})
    pages: dict[str, int] = {name: int(count) for name, count in _VM_LINE.findall(vm_stat_output)}
    if any(name not in pages for name in _VM_USED):
        raise ServiceError("the memory in use could not be read", {})
    return sum(pages[name] for name in _VM_USED) * int(size.group(1))


def volume_name(home: Path, volumes: Path = _VOLUMES) -> str:
    """The name of the volume that holds ``home``, as Finder shows it ("Macintosh HD"): the entry of ``/Volumes`` that
    is that volume (the system's is a link to ``/``, and its data is mounted at ``/System/Volumes/Data``), else the
    last part of the folder it is mounted at. Never a path."""
    mount: Path = home.resolve()
    while not os.path.ismount(mount) and mount != mount.parent:
        mount = mount.parent
    held: set[Path] = {mount} | ({_ROOT} if mount == _DATA_VOLUME else set())
    try:
        entries: list[Path] = sorted(volumes.iterdir())
    except OSError:
        entries = []
    for entry in entries:
        try:
            if entry.resolve() in held:
                return entry.name
        except OSError:
            continue
    if mount in (_ROOT, _DATA_VOLUME):
        return _FALLBACK_NAME
    return mount.name or _FALLBACK_NAME


async def _run(*command: str) -> str:
    """What ``command`` prints, or a ``ServiceError`` when it does not run, fails or is slow."""
    try:
        process = await asyncio.create_subprocess_exec(
            *command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL
        )
        out, _ = await asyncio.wait_for(process.communicate(), timeout=_READ_TIMEOUT_S)
    except (OSError, TimeoutError) as error:
        raise ServiceError("the Mac's load could not be read", {"command": command[0]}) from error
    if process.returncode != 0:
        raise ServiceError("the Mac's load could not be read", {"command": command[0]})
    return out.decode("utf-8", errors="replace")


def _disk(home: Path) -> tuple[int, int]:
    """The free and the whole bytes of the volume of ``home`` (or of its nearest folder that exists)."""
    probe: Path = home
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    usage = shutil.disk_usage(probe)
    return usage.free, usage.total


async def read_mac_stats() -> MacStats:
    """Read the Mac now. The three reads run together, so the sample of the processor (a second) is the whole wait."""
    top, vm_stat, memsize = await asyncio.gather(
        _run("/usr/bin/top", "-l", "2", "-n", "0", "-s", str(_SAMPLE_S)),
        _run("/usr/bin/vm_stat"),
        _run("/usr/sbin/sysctl", "-n", "hw.memsize"),
    )
    home: Path = dot_home()
    free, total = await asyncio.to_thread(_disk, home)
    name: str = await asyncio.to_thread(volume_name, home)
    try:
        memory_total: int = int(memsize.strip())
    except ValueError as error:
        raise ServiceError("the memory could not be read", {}) from error
    return MacStats(
        cpu_percent=cpu_percent_of(top),
        memory_used_bytes=min(memory_used_of(vm_stat), memory_total),
        memory_total_bytes=memory_total,
        disk_free_bytes=free,
        disk_total_bytes=total,
        volume=name,
    )


class MacStatsReader:
    """The Mac's stats, read at most once in :data:`KEEP_S` seconds: viewers that ask meanwhile get the answer kept, and
    those that ask while one is being read wait for that one (so ten viewers are one reading, not ten)."""

    def __init__(
        self,
        read: Callable[[], Awaitable[MacStats]] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._read: Callable[[], Awaitable[MacStats]] = read if read is not None else read_mac_stats
        self._clock: Callable[[], float] = clock
        self._lock: asyncio.Lock = asyncio.Lock()
        self._kept: MacStats | None = None
        self._read_at: float = 0.0

    async def stats(self) -> MacStats:
        async with self._lock:
            now: float = self._clock()
            if self._kept is None or now - self._read_at >= KEEP_S:
                self._kept = await self._read()
                # The time the reading ended: a slow one is kept as long as a quick one.
                self._read_at = self._clock()
            return self._kept
