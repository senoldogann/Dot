// New chat from here (item 2862): which answers start a chat, the key that makes a repeated press one chat, and the two
// places the call leads to.

import assert from "node:assert/strict";
import test from "node:test";

import { branchKeys, branchTarget, canBranch, originHref } from "../../src/dotagent/server/static/js/branchrules.js";

test("only a finished answer of the chat's own starts a chat", () => {
  assert.equal(canBranch({ status: "done", parent_run_id: null }), true);
  assert.equal(canBranch({ status: "failed", parent_run_id: null }), false);
  assert.equal(canBranch({ status: "cancelled", parent_run_id: null }), false);
  assert.equal(canBranch({ status: "running", parent_run_id: null }), false);
  assert.equal(canBranch({ status: "done", parent_run_id: "run_parent" }), false);
});

test("a press sent again after a failure has the same key, and the next answer has its own", () => {
  let made = 0;
  const keys = branchKeys(() => `key-${++made}`);
  assert.equal(keys.of("run_a"), "key-1");
  assert.equal(keys.of("run_a"), "key-1");
  assert.equal(keys.of("run_b"), "key-2");
  keys.done("run_a");
  assert.equal(keys.of("run_a"), "key-3");
});

test("the default keys are ones the daemon takes: 16 to 64 letters, digits and dashes", () => {
  const key = branchKeys().of("run_a");
  assert.match(key, /^[A-Za-z0-9-]{16,64}$/);
});

test("the new chat opens at its run, and the source's link at the answer it was started from", () => {
  assert.equal(branchTarget({ run_id: "run_abc123" }), "/runs/run_abc123");
  assert.equal(originHref({ run_id: "run_abc123" }), "#/runs/run_abc123");
  assert.equal(branchTarget({ run_id: "a/b" }), "/runs/a%2Fb");
});
