// The words of a saved output (item 2868): how the viewer's picker names a revision and what a row says under its title.

import assert from "node:assert/strict";
import test from "node:test";

import { restorable, revisionLabel, savedMeta } from "../../src/dotagent/server/static/js/savedwords.js";

test("the picker names a revision by its number, how it came to be and when, the current one saying so", () => {
  assert.equal(revisionLabel({ revision: 1, source: "save" }, 3, "2h ago"), "Revision 1, saved 2h ago");
  assert.equal(revisionLabel({ revision: 2, source: "update" }, 3, "1h ago"), "Revision 2, updated by Dot 1h ago");
  assert.equal(revisionLabel({ revision: 3, source: "restore" }, 3, "just now"), "Revision 3, restored just now (current)");
});

test("a revision of a way not known is told as a saved one, never as nothing", () => {
  assert.equal(revisionLabel({ revision: 4, source: "other" }, 9, "now"), "Revision 4, saved now");
});

test("a row says the revision its output is at and when it changed", () => {
  assert.equal(savedMeta({ revision: 5 }, "yesterday"), "Revision 5, changed yesterday");
});

test("restoring is offered for an earlier revision only, never for the current one", () => {
  assert.equal(restorable(2, 3), true);
  assert.equal(restorable(3, 3), false);
});
