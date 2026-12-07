// The window of earlier turns a chat draws as it opens (items 2633 and 2673), as the page uses it: the newest few are
// drawn, the rest of the page read is held for "Load earlier activity".

import assert from "node:assert/strict";
import { test } from "node:test";

import { DRAWN_TURNS, openingStart } from "../../src/dotagent/server/static/js/historywindow.js";

/** Runs as the page lists them, oldest first. */
function runs(count) {
  return Array.from({ length: count }, (_unused, index) => ({ id: `run_${String(index).padStart(3, "0")}` }));
}

test("a chat opens on its newest turns and holds the rest of the page", () => {
  const earlier = runs(30);
  assert.equal(openingStart(earlier, DRAWN_TURNS), 24);
  assert.equal(earlier.length - openingStart(earlier, DRAWN_TURNS), DRAWN_TURNS);
});

test("a chat shorter than the window draws every earlier turn", () => {
  assert.equal(openingStart(runs(3), DRAWN_TURNS), 0);
  assert.equal(openingStart([], DRAWN_TURNS), 0);
  assert.equal(openingStart(runs(6), DRAWN_TURNS), 0);
});

test("a chat of exactly one more turn than the window holds one", () => {
  assert.equal(openingStart(runs(7), DRAWN_TURNS), 1);
});

test("the window is never wider than the page it is asked of", () => {
  assert.equal(openingStart(runs(2), 30), 0);
  assert.equal(openingStart(runs(2), 1), 1);
});
