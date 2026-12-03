// How a drag to the left reads and slides (item 2450), as DotNext's TimeReveal tests.
import assert from "node:assert/strict";
import { test } from "node:test";

import { DRAG_SLOP_PX, TIME_COLUMN_PX, dragIntent, revealOffset } from "../../src/dotagent/server/static/js/revealrules.js";

test("only a drag to the left that is more across than down shows the times", () => {
  assert.equal(dragIntent(-4, 1), "undecided");
  assert.equal(dragIntent(-DRAG_SLOP_PX, 0), "reveal");
  assert.equal(dragIntent(-30, 10), "reveal");
  assert.equal(dragIntent(-30, 25), "other");
  assert.equal(dragIntent(30, 0), "other");
  assert.equal(dragIntent(2, 40), "other");
});

test("the slide follows the finger to the column's width, then gives a fifth", () => {
  assert.equal(revealOffset(20), 0);
  assert.equal(revealOffset(-40), 40);
  assert.equal(revealOffset(-TIME_COLUMN_PX), TIME_COLUMN_PX);
  assert.equal(revealOffset(-TIME_COLUMN_PX - 50), TIME_COLUMN_PX + 10);
});
