import assert from "node:assert/strict";
import { test } from "node:test";

import { atEnd, END_SLACK_PX, FAR_PX, followsAfterScroll, readerMovesUp } from "../../src/dotagent/server/static/js/followrules.js";

test("the reader's move up stops the follow at once, even a wheel's step from the end (item 2110)", () => {
  assert.equal(followsAfterScroll({ following: true, distance: 3, movedUp: true, byReader: true }), false);
  assert.equal(followsAfterScroll({ following: true, distance: 100, movedUp: true, byReader: true }), false);
});

test("a move up that is not the reader's stops nothing near the end; far from it, it is theirs", () => {
  assert.equal(followsAfterScroll({ following: true, distance: 60, movedUp: true, byReader: false }), true);
  assert.equal(followsAfterScroll({ following: true, distance: FAR_PX + 1, movedUp: true, byReader: false }), false);
});

test("only the end starts the follow again", () => {
  assert.equal(followsAfterScroll({ following: false, distance: 40, movedUp: false, byReader: true }), false);
  assert.equal(followsAfterScroll({ following: false, distance: 0, movedUp: false, byReader: true }), true);
  assert.equal(followsAfterScroll({ following: true, distance: 500, movedUp: false, byReader: false }), true, "the end moved on by itself");
  assert.equal(atEnd(END_SLACK_PX), true);
  assert.equal(atEnd(END_SLACK_PX + 1), false);
});

test("a wheel, a finger and a key say a move up before the page moved", () => {
  assert.equal(readerMovesUp({ type: "wheel", deltaY: -4 }), true);
  assert.equal(readerMovesUp({ type: "wheel", deltaY: 4 }), false);
  assert.equal(readerMovesUp({ type: "touchmove", fingerDown: 6 }), true, "a finger going down moves the page up");
  assert.equal(readerMovesUp({ type: "touchmove", fingerDown: -6 }), false);
  assert.equal(readerMovesUp({ type: "keydown", key: "PageUp", inField: false }), true);
  assert.equal(readerMovesUp({ type: "keydown", key: "ArrowUp", inField: true }), false, "a caret moving in the composer is not a scroll");
  assert.equal(readerMovesUp({ type: "keydown", key: "End", inField: false }), false);
});
