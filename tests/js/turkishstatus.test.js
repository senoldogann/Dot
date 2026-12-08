// A run's status and a schedule's moments read in Turkish on a Turkish interface (item 2901, issue 1931): the status
// badge, the schedules' last status and the daemon's "Mon 2026-12-07 03:43". Each test file runs in a process of its own,
// so the language is chosen here before the modules that read it as they load.

import assert from "node:assert/strict";
import test from "node:test";

import { TR } from "../../src/dotagent/server/static/js/lang/tr.js";

globalThis.localStorage = { getItem: (key) => (key === "dot.uiLanguage" ? "tr" : null), setItem: () => undefined, removeItem: () => undefined };
const { statusWord } = await import("../../src/dotagent/server/static/js/statuswords.js");
const { stampWords } = await import("../../src/dotagent/server/static/js/rhythm.js");
const { levelLabel } = await import("../../src/dotagent/server/static/js/efforts.js");

test("a run's status is said in Turkish, and a status with no words of its own stays as it is", () => {
  assert.equal(statusWord("done"), TR["timeline.statusDone"]);
  assert.equal(statusWord("done"), "bitti");
  assert.equal(statusWord("cancelled"), "durduruldu");
  assert.equal(statusWord("running"), "çalışıyor");
  assert.equal(statusWord("blocked"), TR["timeline.statusWaiting"]);
  assert.equal(statusWord("failed"), TR["timeline.statusFailed"]);
  assert.equal(statusWord("switched off after 3 failures"), "switched off after 3 failures");
});

test("a reasoning level is said in Turkish", () => {
  assert.equal(levelLabel("medium"), "Orta");
});

test("the daemon's moment takes the weekday of the interface's language and keeps the rest", () => {
  assert.equal(stampWords("Mon 2026-12-07 03:43"), "Pzt 2026-12-07 03:43");
  assert.equal(stampWords("Sun 2026-12-13 18:00"), "Paz 2026-12-13 18:00");
  // Not a moment: returned as it is.
  assert.equal(stampWords("today"), "today");
  assert.equal(stampWords(""), "");
});
