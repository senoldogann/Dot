"""The Mac at a glance (item 2834): what ``top``, ``vm_stat`` and the volumes say, read into numbers; the shape of
``GET /api/system/stats``; and its two seconds of keeping, so that several viewers are one reading."""

import asyncio
import os
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from dotagent.core.errors import ServiceError
from dotagent.server.macstats import KEEP_S, MacStats, MacStatsReader, cpu_percent_of, memory_used_of, volume_name
from dotagent.server.routes_macstats import mac_stats_router

# What macOS prints, as it prints it (the first CPU line of ``top -l 2`` is since the start; the second is the sample).
TOP: str = """Processes: 512 total, 3 running, 509 sleeping, 2300 threads
2026/12/07 10:00:00
Load Avg: 2.11, 2.40, 2.55
CPU usage: 9.00% user, 4.00% sys, 87.00% idle
SharedLibs: 600M resident, 120M data, 60M linkedit.
Processes: 514 total, 2 running, 512 sleeping, 2310 threads
2026/12/07 10:00:01
Load Avg: 2.11, 2.40, 2.55
CPU usage: 28.40% user, 13.60% sys, 58.00% idle
"""
VM_STAT: str = """Mach Virtual Memory Statistics: (page size of 16384 bytes)
Pages free:                               20000.
Pages active:                            300000.
Pages inactive:                          280000.
Pages speculative:                         5000.
Pages wired down:                        150000.
Pages occupied by compressor:             50000.
"""


def test_the_load_is_what_the_second_sample_does_not_call_idle() -> None:
    assert cpu_percent_of(TOP) == 42.0
    with pytest.raises(ServiceError):
        cpu_percent_of("nothing of the kind")


def test_the_memory_in_use_is_active_wired_and_compressed_pages() -> None:
    assert memory_used_of(VM_STAT) == (300000 + 150000 + 50000) * 16384
    with pytest.raises(ServiceError):
        memory_used_of("Mach Virtual Memory Statistics: (page size of 16384 bytes)\nPages free: 1.\n")
    with pytest.raises(ServiceError):
        memory_used_of("Pages active: 1.\n")


def test_the_volume_is_named_and_its_path_is_not_told(tmp_path: Path) -> None:
    home: Path = tmp_path / "home"
    home.mkdir()
    mount: Path = home.resolve()
    while not os.path.ismount(mount):
        mount = mount.parent
    # ``/Volumes`` holds a link to each volume that is mounted, by its name; the home's is the one that is found.
    volumes: Path = tmp_path / "Volumes"
    volumes.mkdir()
    (volumes / "Backup").mkdir()
    (volumes / "Work Disk").symlink_to(mount)
    assert volume_name(home, volumes) == "Work Disk"
    # With no link to it, the name is the last part of where it is mounted: never a longer path.
    assert "/" not in volume_name(home, tmp_path / "nothing here")


def _stats(cpu: float) -> MacStats:
    return MacStats(
        cpu_percent=cpu,
        memory_used_bytes=10 * 1024**3,
        memory_total_bytes=16 * 1024**3,
        disk_free_bytes=500 * 1024**3,
        disk_total_bytes=1000 * 1024**3,
        volume="Macintosh HD",
    )


class _Reads:
    """A reading that counts itself, and a clock that the test turns."""

    def __init__(self) -> None:
        self.count: int = 0
        self.now: float = 100.0

    async def read(self) -> MacStats:
        self.count += 1
        await asyncio.sleep(0)
        return _stats(float(self.count))

    def clock(self) -> float:
        return self.now


def test_the_route_answers_the_shape_the_panels_read() -> None:
    reads: _Reads = _Reads()
    app: FastAPI = FastAPI()
    app.include_router(mac_stats_router(MacStatsReader(reads.read, reads.clock)))
    with TestClient(app) as client:
        answer = client.get("/api/system/stats")
    assert answer.status_code == 200
    assert answer.json() == {
        "cpu_percent": 1.0,
        "memory_used_bytes": 10 * 1024**3,
        "memory_total_bytes": 16 * 1024**3,
        "disk_free_bytes": 500 * 1024**3,
        "disk_total_bytes": 1000 * 1024**3,
        "volume": "Macintosh HD",
    }


def test_an_answer_is_kept_for_two_seconds_and_then_read_again() -> None:
    reads: _Reads = _Reads()
    app: FastAPI = FastAPI()
    app.include_router(mac_stats_router(MacStatsReader(reads.read, reads.clock)))
    with TestClient(app) as client:
        first = client.get("/api/system/stats").json()
        reads.now += KEEP_S - 0.5
        assert client.get("/api/system/stats").json() == first
        assert reads.count == 1
        reads.now += 0.5
        assert client.get("/api/system/stats").json()["cpu_percent"] == 2.0
        assert reads.count == 2


async def test_viewers_that_ask_together_are_one_reading() -> None:
    reads: _Reads = _Reads()
    reader: MacStatsReader = MacStatsReader(reads.read, reads.clock)
    answers: list[MacStats] = await asyncio.gather(*(reader.stats() for _ in range(10)))
    assert reads.count == 1
    assert {answer.cpu_percent for answer in answers} == {1.0}
