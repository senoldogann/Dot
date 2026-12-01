// The daily numbers of Settings › Maintenance › Speed (item 2305): a line's series over the days, today's change since
// yesterday and which way is better, and how a value is written.

import assert from "node:assert/strict";
import { test } from "node:test";

import { DAILY_LINES, barHeights, changeOf, formatDelta, formatValue, seriesOf } from "../../src/dotagent/server/static/js/dailyrules.js";

const VIEW = {
  days: ["2026-11-29", "2026-11-30", "2026-12-01"],
  today: "2026-12-01",
  rows: [
    { day: "2026-11-30", name: "runs", dim: "", value: 5, n: 5 },
    { day: "2026-12-01", name: "runs", dim: "", value: 2, n: 2 },
    { day: "2026-11-30", name: "ending", dim: "stopped", value: 3, n: 3 },
    { day: "2026-11-30", name: "tool_errors", dim: "", value: 2, n: 40 },
    { day: "2026-12-01", name: "tool_errors", dim: "", value: 1, n: 10 },
    { day: "2026-11-30", name: "first_text_p50", dim: "", value: 4.2, n: 7 },
    { day: "2026-12-01", name: "first_text_p50", dim: "m:a", value: 1.0, n: 1 },
  ],
};

/** @param {string} id */
function line(id) {
  const found = DAILY_LINES.find((one) => one.id === id);
  assert.ok(found, id);
  return found;
}

test("a count is 0 on a day that was read and unknown on one that was not; a rate is its value over its n", () => {
  assert.deepEqual(seriesOf(VIEW, line("stopped")), [null, 3, 0]);
  assert.deepEqual(seriesOf(VIEW, line("toolErrors")), [null, 0.05, 0.1]);
  // Today's first words seen by one model only: the whole day's row is not there, so today has none.
  assert.deepEqual(seriesOf(VIEW, line("firstText")), [null, 4.2, null]);
});

test("today stands against yesterday, better or worse by the line's own way", () => {
  assert.deepEqual(changeOf([null, 3, 0], "lower"), { now: 0, before: 3, delta: -3, verdict: "better" });
  assert.deepEqual(changeOf([0.5, 0.6], "higher"), { now: 0.6, before: 0.5, delta: 0.09999999999999998, verdict: "better" });
  assert.equal(changeOf([2, 2], "lower").verdict, "same");
  assert.equal(changeOf([4.2, null], "lower").verdict, null);
  assert.equal(changeOf([], "lower").now, null);
});

test("a value is written in seconds or minutes, percent, thousands or millions", () => {
  assert.equal(formatValue("seconds", 2.04), "2 s");
  assert.equal(formatValue("seconds", 105), "1.8 min");
  assert.equal(formatValue("share", 0.6), "60 %");
  assert.equal(formatValue("amount", 3_941_865), "3.9 M");
  assert.equal(formatValue("amount", 2500), "3 k");
  assert.equal(formatValue("count", 11), "11");
});

test("a move is written in points for a share, and one too small to show is none", () => {
  assert.equal(formatDelta("share", -0.21), "21 points");
  assert.equal(formatDelta("share", 0.01), "1 point");
  assert.equal(formatDelta("rate", 0.004), null);
  assert.equal(formatDelta("seconds", 0.8), "0.8 s");
  assert.equal(formatDelta("seconds", 0.01), null);
  assert.equal(formatDelta("count", -10), "10");
});

test("the bars are shares of the largest, a day with none kept apart", () => {
  assert.deepEqual(barHeights([null, 2, 4]), [null, 0.5, 1]);
  assert.deepEqual(barHeights([0, 0]), [0, 0]);
});

test("every line reads a row the daemon writes, and each id is once", () => {
  const names = new Set(["first_text_p50", "first_token_p50", "run_done_p50", "gap_daemon_p95", "daemon_ready_max", "achieved_share", "ending", "retries", "steers", "questions", "stalls", "tool_errors", "tokens_per_done", "cache_share"]);
  for (const one of DAILY_LINES) {
    assert.ok(names.has(one.name), one.name);
  }
  assert.equal(new Set(DAILY_LINES.map((one) => one.id)).size, DAILY_LINES.length);
});
