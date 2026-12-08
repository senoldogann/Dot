// Try on a skill (item 2863): the example goes into the new chat's box as a draft, after what was typed, once.
import assert from "node:assert/strict";
import { test } from "node:test";

import { draftWithExample } from "../../src/dotagent/server/static/js/exampledraft.js";

test("an empty box takes the example as its words and keeps the files and picks it had", () => {
  assert.deepEqual(draftWithExample(null, "Send the mail."), { text: "Send the mail.", files: [] });
  const picks = { plugins: [], skills: ["a"], plan_first: false };
  assert.deepEqual(draftWithExample({ text: "  \n", files: ["f"], picks }, "Send the mail."), { text: "Send the mail.", files: ["f"], picks });
});

test("what was typed stays, with the example after a blank line", () => {
  assert.equal(draftWithExample({ text: "Hello \n", files: [] }, "Send the mail.").text, "Hello\n\nSend the mail.");
});

test("an example already in the box is not added again", () => {
  const box = { text: "Hello\n\nSend the mail.", files: [] };
  assert.equal(draftWithExample(box, "Send the mail."), box);
});
