// The Mac at a glance (item 2834): the rows of the details panel read from the daemon's stats.

import assert from "node:assert/strict";
import test from "node:test";

import { formatSize, fraction, readStats, statRows } from "../../src/dotagent/server/static/js/macstatswords.js";

const GIB = 1024 ** 3;
const GB = 1000 ** 3;
const STATS = {
  cpu_percent: 41.6,
  memory_used_bytes: 10.3 * GIB,
  memory_total_bytes: 16 * GIB,
  disk_free_bytes: 67.7 * GB,
  disk_total_bytes: 500 * GB,
  volume: "Macintosh HD",
};

test("a size reads in the unit that fits, one decimal, as the locale writes it", () => {
  assert.equal(formatSize(10.3 * GIB, 1024, "en-US"), "10.3 GB");
  assert.equal(formatSize(16 * GIB, 1024, "en-US"), "16.0 GB");
  assert.equal(formatSize(67.7 * GB, 1000, "en-US"), "67.7 GB");
  assert.equal(formatSize(1.5 * 1000 ** 4, 1000, "en-US"), "1.5 TB");
  assert.equal(formatSize(512 * 1024 ** 2, 1024, "en-US"), "512.0 MB");
  assert.equal(formatSize(10.3 * GIB, 1024, "tr-TR"), "10,3 GB");
});

test("the three rows: the load, the memory used over all, the share of the disk used", () => {
  const rows = statRows(STATS, "en-US");
  assert.equal(rows.cpu.percent, "42");
  assert.ok(Math.abs(rows.cpu.ratio - 0.416) < 1e-9);
  assert.equal(rows.memory.used, "10.3 GB");
  assert.equal(rows.memory.total, "16.0 GB");
  assert.ok(Math.abs(rows.memory.ratio - 10.3 / 16) < 1e-9);
  assert.equal(rows.disk.free, "67.7 GB");
  assert.equal(rows.disk.total, "500.0 GB");
  assert.equal(rows.disk.volume, "Macintosh HD");
  assert.ok(Math.abs(rows.disk.ratio - (1 - 67.7 / 500)) < 1e-9);
});

test("a bar never leaves its track, and an empty whole is an empty bar", () => {
  assert.equal(fraction(5, 0), 0);
  assert.equal(fraction(30, 20), 1);
  assert.equal(fraction(-1, 20), 0);
  assert.equal(statRows({ ...STATS, cpu_percent: 140 }, "en-US").cpu.ratio, 1);
  assert.equal(statRows({ ...STATS, disk_total_bytes: 0, disk_free_bytes: 0 }, "en-US").disk.ratio, 1);
});

test("what is not the daemon's shape is not read", () => {
  assert.deepEqual(readStats(STATS), STATS);
  assert.equal(readStats(null), null);
  assert.equal(readStats("nothing"), null);
  assert.equal(readStats({ ...STATS, cpu_percent: "42" }), null);
  assert.equal(readStats({ ...STATS, memory_total_bytes: Number.NaN }), null);
  assert.equal(readStats({ ...STATS, disk_free_bytes: -1 }), null);
  assert.equal(readStats({ ...STATS, volume: 3 })?.volume, "");
});
