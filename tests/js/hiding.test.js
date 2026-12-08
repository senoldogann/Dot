// Hide instead of delete (item 2465): which rows stand under Hidden, and how a finger's swipe on a row reads.

import assert from "node:assert/strict";
import test from "node:test";

import { ROW_SWIPE_MOST_PX, ROW_SWIPE_PX, isHiddenOwner, isHiddenChat, swipeActs, swipePull } from "../../src/dotagent/server/static/js/hiding.js";

test("a chat is hidden by its flag alone, and a daemon that sends none hides nothing", () => {
  assert.equal(isHiddenChat({ hidden_at: 1_700_000_000 }), true);
  assert.equal(isHiddenChat({ hidden_at: null }), false);
  assert.equal(isHiddenChat({}), false);
});

test("a hidden bot that waits for the owner stays in sight", () => {
  assert.equal(isHiddenOwner({ hidden: true, state: "rest" }), true);
  assert.equal(isHiddenOwner({ hidden: true, state: "working" }), true);
  assert.equal(isHiddenOwner({ hidden: true, state: "needs" }), false);
  assert.equal(isHiddenOwner({ hidden: false, state: "rest" }), false);
});

test("a hidden group chat stands under Hidden by the same rule as a bot (item 2880)", () => {
  assert.equal(isHiddenOwner({ hidden: true, state: "rest" }), true);
  assert.equal(isHiddenOwner({ hidden: true, state: "needs" }), false);
});

test("a row follows a finger to the left only, more across than down, and no further than its most", () => {
  assert.equal(swipePull(-40, 5), -40);
  assert.equal(swipePull(40, 0), 0);
  assert.equal(swipePull(-40, 30), 0);
  assert.equal(swipePull(-400, 10), -ROW_SWIPE_MOST_PX);
});

test("a release acts past the threshold, and a scroll never does", () => {
  assert.equal(swipeActs(-ROW_SWIPE_PX, 0), true);
  assert.equal(swipeActs(-ROW_SWIPE_PX + 1, 0), false);
  assert.equal(swipeActs(-200, 150), false);
  assert.equal(swipeActs(200, 0), false);
});
