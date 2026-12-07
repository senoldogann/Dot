// The versions of a learned skill, compared and said in words (item 585).

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  countChanges,
  describeVersion,
  markOf,
  stepChanges,
} from "../../src/dotagent/server/static/js/skilldiff.js";

test("the steps of a version against the version before it read as kept, dropped and added", () => {
  const before = ["Open the inbox.", "Send the first mail.", "Close it."];
  const after = ["Open the inbox.", "Send the mails.", "Count the replies.", "Close it."];
  assert.deepEqual(stepChanges(before, after), [
    { sign: " ", text: "Open the inbox." },
    { sign: "-", text: "Send the first mail." },
    { sign: "+", text: "Send the mails." },
    { sign: "+", text: "Count the replies." },
    { sign: " ", text: "Close it." },
  ]);
});

test("a version with no step of the other's is all dropped and all added, and two empty ones differ in nothing", () => {
  assert.deepEqual(stepChanges(["a", "b"], []), [
    { sign: "-", text: "a" },
    { sign: "-", text: "b" },
  ]);
  assert.deepEqual(stepChanges([], ["a"]), [{ sign: "+", text: "a" }]);
  assert.deepEqual(stepChanges([], []), []);
  assert.deepEqual(stepChanges(["a", "b"], ["a", "b"]), [
    { sign: " ", text: "a" },
    { sign: " ", text: "b" },
  ]);
});

test("a step that moved is dropped where it was and added where it is, and a repeated step is matched once each", () => {
  assert.deepEqual(stepChanges(["a", "b", "c"], ["b", "c", "a"]), [
    { sign: "-", text: "a" },
    { sign: " ", text: "b" },
    { sign: " ", text: "c" },
    { sign: "+", text: "a" },
  ]);
  assert.deepEqual(countChanges(stepChanges(["x", "x"], ["x"])), { kept: 1, added: 0, dropped: 1 });
});

test("the changes are counted", () => {
  const changes = stepChanges(["a", "b", "c"], ["a", "d", "e", "c"]);
  assert.deepEqual(countChanges(changes), { kept: 2, added: 2, dropped: 1 });
  assert.deepEqual(countChanges([]), { kept: 0, added: 0, dropped: 0 });
});

test("how a version came to be is said by its change, with what it took in or the words it was made at", () => {
  const note = (change, more = {}) => ({ change, from_version: null, merged: [], words: null, ...more });
  assert.equal(describeVersion(note("learned")), "Learned from a task");
  assert.equal(describeVersion(note("relearned")), "Rewritten by a later task");
  assert.equal(describeVersion(note("taught")), "Taught by you");
  assert.equal(describeVersion(note("restored", { from_version: 2 })), "Restored from version 2");
  assert.equal(describeVersion(note("merged", { merged: ["learned-a", "learned-b"] })), "Merged with learned-a, learned-b");
  assert.equal(describeVersion(note("merged")), "Merged with another skill");
  assert.equal(describeVersion(note("revised", { words: "Open the inbox first." })), "Revised at your word: Open the inbox first.");
  assert.equal(describeVersion(note("revised")), "Revised at your word");
  assert.equal(describeVersion(note("something else")), "something else");
});

test("a version's mark says where its steps come from, and nothing for steps offered as written", () => {
  assert.equal(markOf(false), null);
  assert.equal(markOf(true), "Task read outside content");
  assert.equal(markOf(null), "Origin unknown");
});
