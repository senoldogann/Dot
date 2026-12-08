"""Unit tests for lock-free steady-state _refresh_memory_index and WAL pragmas (item 2930)."""

from __future__ import annotations

import asyncio
import sqlite3
from pathlib import Path

import aiosqlite

from dotagent.store.db import Store, _refresh_memory_index


async def test_refresh_memory_index_takes_no_write_lock_when_in_sync(tmp_path: Path) -> None:
    """When memories_fts already matches memories, _refresh_memory_index completes on a read-only WAL snapshot even
    while another process holds BEGIN IMMEDIATE."""
    database: Path = tmp_path / "dot.db"
    first: Store = await Store.open(database, tmp_path / "images")
    await first.add_memory("Owner prefers concise Turkish replies.", ["prefs"], None, None, None, False)
    await first.close()

    holder: sqlite3.Connection = sqlite3.connect(database, isolation_level=None)
    try:
        holder.execute("BEGIN IMMEDIATE")
        conn: aiosqlite.Connection = await aiosqlite.connect(database)
        try:
            conn.row_factory = aiosqlite.Row
            async with asyncio.timeout(2.0):
                await _refresh_memory_index(conn)
        finally:
            await conn.close()
        holder.execute("ROLLBACK")
    finally:
        holder.close()


async def test_store_open_applies_wal_cache_and_temp_store_pragmas(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.db", tmp_path / "images")
    try:
        async with store._db.execute("PRAGMA cache_size") as cur:
            cache_row = await cur.fetchone()
        async with store._db.execute("PRAGMA temp_store") as cur:
            temp_row = await cur.fetchone()
        assert cache_row is not None and int(cache_row[0]) == -16384
        assert temp_row is not None and int(temp_row[0]) == 2
    finally:
        await store.close()
