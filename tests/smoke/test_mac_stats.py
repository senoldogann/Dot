"""``GET /api/system/stats`` (item 2834), on a served daemon: it answers behind the guard (no token, no answer), to the
installation's token and to a paired phone's key, in the shape the panels read. The Mac's own tools are replaced by a
reading of fixed numbers: what they print is read in ``tests/unit/test_mac_stats.py``."""

from pathlib import Path

import pytest
from phone_stand_ins import MAC, own_home_of, pair_phone, served

from dotagent.server import macstats
from dotagent.server.macstats import MacStats

pytestmark = pytest.mark.asyncio

_GB: int = 1024**3


async def _fixed() -> MacStats:
    return MacStats(
        cpu_percent=42.0,
        memory_used_bytes=10 * _GB,
        memory_total_bytes=16 * _GB,
        disk_free_bytes=68 * _GB,
        disk_total_bytes=500 * _GB,
        volume="Macintosh HD",
    )


async def test_the_stats_answer_behind_the_guard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home: Path = own_home_of(tmp_path, monkeypatch)
    monkeypatch.setattr(macstats, "read_mac_stats", _fixed)
    async with served(home) as (client, _, _):
        assert (await client.get("/system/stats")).status_code == 401
        asked = await client.get("/system/stats", headers=MAC)
        assert asked.status_code == 200
        assert asked.json()["cpu_percent"] == 42.0
        assert asked.json()["volume"] == "Macintosh HD"
        assert set(asked.json()) == {
            "cpu_percent",
            "memory_used_bytes",
            "memory_total_bytes",
            "disk_free_bytes",
            "disk_total_bytes",
            "volume",
        }
        _, phone = await pair_phone(client)
        assert (await client.get("/system/stats", headers=phone)).status_code == 200
