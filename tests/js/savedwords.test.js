// The words of a saved output (item 2867): what a row of the Saved list says under its title.

import assert from "node:assert/strict";
import test from "node:test";

import { savedMeta } from "../../src/dotagent/server/static/js/savedwords.js";

test("a row says the revision its output is at and when it changed", () => {
  assert.equal(savedMeta({ revision: 5 }, "yesterday"), "Revision 5, changed yesterday");
});
