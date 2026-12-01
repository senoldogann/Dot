// How many rows a section of the sidebar shows before its "Show more" (item 2281).

import assert from "node:assert/strict";
import test from "node:test";

import { SECTION_ROWS, capToggle, cappedItems } from "../../src/dotagent/server/static/js/sidecap.js";

const items = ["a", "b", "c", "d", "e", "f"];
const none = () => false;

test("a section shows three rows and says how many stand behind its Show more", () => {
  assert.equal(SECTION_ROWS, 3);
  assert.deepEqual(cappedItems(items, false, none), { shown: ["a", "b", "c"], hidden: 3 });
  assert.equal(capToggle(items.length, 3, false), "more");
});

test("an opened section shows every row and offers Show less", () => {
  assert.deepEqual(cappedItems(items, true, none), { shown: items, hidden: 0 });
  assert.equal(capToggle(items.length, 0, true), "less");
});

test("a section of three or fewer rows has no button, opened or not", () => {
  assert.deepEqual(cappedItems(["a", "b", "c"], false, none), { shown: ["a", "b", "c"], hidden: 0 });
  assert.equal(capToggle(3, 0, false), null);
  assert.equal(capToggle(3, 0, true), null);
});

test("the chat open on the page stands in the list wherever it is, in its place", () => {
  assert.deepEqual(cappedItems(items, false, (item) => item === "e"), { shown: ["a", "b", "c", "e"], hidden: 2 });
  assert.deepEqual(cappedItems(items, false, (item) => item === "b"), { shown: ["a", "b", "c"], hidden: 3 });
});
