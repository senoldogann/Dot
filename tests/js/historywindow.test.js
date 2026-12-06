// The window of earlier turns a chat draws as it opens (items 2633 and 2673), as the page uses it: the newest few are
// drawn, the rest of the page read is held for "Load earlier activity", and a kept reading place draws through its
// message.

import assert from "node:assert/strict";
import { test } from "node:test";

import { DRAWN_TURNS, openingStart } from "../../src/dotagent/server/static/js/historywindow.js";

/** Runs as the page lists them, oldest first. */
function runs(count) {
  return Array.from({ length: count }, (_unused, index) => ({ id: `run_${String(index).padStart(3, "0")}` }));
}

test("a chat opens on its newest turns and holds the rest of the page", () => {
  const earlier = runs(30);
  assert.equal(openingStart(earlier), 24);
  assert.equal(earlier.length - openingStart(earlier), DRAWN_TURNS);
});

test("a chat shorter than the window draws every earlier turn", () => {
  assert.equal(openingStart(runs(3)), 0);
  assert.equal(openingStart([]), 0);
  assert.equal(openingStart(runs(6)), 0);
});

test("a chat of exactly one more turn than the window holds one", () => {
  assert.equal(openingStart(runs(7)), 1);
});

test("a kept place inside the window draws the window", () => {
  const earlier = runs(30);
  assert.equal(openingStart(earlier, DRAWN_TURNS, earlier[28].id), 24);
  assert.equal(openingStart(earlier, DRAWN_TURNS, earlier[29].id), 24);
});

test("a kept place older than the window draws from its turn on", () => {
  const earlier = runs(30);
  assert.equal(openingStart(earlier, DRAWN_TURNS, earlier[10].id), 10);
  assert.equal(openingStart(earlier, DRAWN_TURNS, earlier[0].id), 0);
});

test("a kept place the chat does not hold leaves the newest window, as none does", () => {
  const earlier = runs(30);
  assert.equal(openingStart(earlier, DRAWN_TURNS, "run_gone"), 24);
  assert.equal(openingStart(earlier, DRAWN_TURNS, null), 24);
});

test("the window is never wider than the page it is asked of", () => {
  assert.equal(openingStart(runs(2), 30), 0);
  assert.equal(openingStart(runs(2), 1), 1);
});
