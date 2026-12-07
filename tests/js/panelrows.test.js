// How many rows a long list of the side panel shows before its "Show N more" (item 2765).

import assert from "node:assert/strict";
import test from "node:test";

import { PANEL_ROWS, rowsShown, rowsToggle } from "../../src/dotagent/server/static/js/panelrows.js";

test("a list shows five rows and says how many stand behind its Show more", () => {
  assert.equal(PANEL_ROWS, 5);
  assert.equal(rowsShown(8, false), 5);
  assert.deepEqual(rowsToggle(8, false), { kind: "more", hidden: 3 });
});

test("an opened list shows every row and offers Show less", () => {
  assert.equal(rowsShown(8, true), 8);
  assert.deepEqual(rowsToggle(8, true), { kind: "less" });
});

test("a list of five rows or fewer shows them all and has no button, opened or not", () => {
  for (const open of [false, true]) {
    assert.equal(rowsShown(5, open), 5);
    assert.equal(rowsShown(0, open), 0);
    assert.equal(rowsToggle(5, open), null);
    assert.equal(rowsToggle(0, open), null);
  }
});

test("six rows hide one", () => {
  assert.equal(rowsShown(6, false), 5);
  assert.deepEqual(rowsToggle(6, false), { kind: "more", hidden: 1 });
});
