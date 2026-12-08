// In English the status words and the daemon's moments read as the daemon writes them (item 2901): the words went through
// the catalogue, which is the same text, and the weekday of a moment is left as written.

import assert from "node:assert/strict";
import test from "node:test";

import { levelLabel } from "../../src/dotagent/server/static/js/efforts.js";
import { statusWord } from "../../src/dotagent/server/static/js/statuswords.js";
import { stampWords } from "../../src/dotagent/server/static/js/rhythm.js";

test("a run's status reads as the daemon names it, a blocked one as waiting", () => {
  for (const status of ["queued", "running", "done", "failed", "cancelled", "waiting"]) {
    assert.equal(statusWord(status), status);
  }
  assert.equal(statusWord("blocked"), "waiting");
  assert.equal(statusWord("skipped: busy"), "skipped: busy");
  assert.equal(levelLabel("medium"), "Medium");
});

test("a moment keeps its weekday", () => {
  assert.equal(stampWords("Mon 2026-12-07 03:43"), "Mon 2026-12-07 03:43");
});
