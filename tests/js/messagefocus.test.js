// Where a held message stands (item 2449), as DotNext's FocusPlacement tests.
import assert from "node:assert/strict";
import { test } from "node:test";

import { focusPlacement } from "../../src/dotagent/server/static/js/messagefocus.js";

const SCREEN = { gap: 8, viewTop: 12, viewBottom: 832 };

test("a held message that fits stays where it was, its reactions over it", () => {
  assert.deepEqual(focusPlacement({ top: 300, height: 100, bar: 52, menu: 200, ...SCREEN }), { top: 240, messageHeight: 100 });
});

test("a message near the foot moves up just enough for its menu, one near the top down for its reactions", () => {
  // 52 + 8 + 100 + 8 + 200 = 368 tall: from 464 it ends at the screen's foot.
  assert.deepEqual(focusPlacement({ top: 700, height: 100, bar: 52, menu: 200, ...SCREEN }), { top: 464, messageHeight: 100 });
  assert.deepEqual(focusPlacement({ top: 20, height: 100, bar: 52, menu: 200, ...SCREEN }), { top: 12, messageHeight: 100 });
});

test("a message taller than the room left is shown from its start to that height", () => {
  assert.deepEqual(focusPlacement({ top: -400, height: 2000, bar: 52, menu: 200, ...SCREEN }), { top: 12, messageHeight: 552 });
});

test("a message with no reactions (yours) has no room kept over it", () => {
  assert.deepEqual(focusPlacement({ top: 300, height: 60, bar: 0, menu: 150, ...SCREEN }), { top: 300, messageHeight: 60 });
});
