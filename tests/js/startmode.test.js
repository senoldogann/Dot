import assert from "node:assert/strict";
import { test } from "node:test";

import { startingMode } from "../../src/dotagent/server/static/js/startmode.js";

const kept = (mode) => ({ mode, model: null, effort: null, speed: "standard", approvals: null, goal_mode: null });

test("a chat that keeps no choices starts on Auto, whatever mode its newest run ran in (item 2881)", () => {
  assert.equal(startingMode(null), "auto");
});

test("a chat kept on Auto starts on Auto", () => {
  assert.equal(startingMode(kept("auto")), "auto");
});

test("a mode the owner picked for the chat stays: Chat and Research are kept as picked", () => {
  assert.equal(startingMode(kept("chat")), "chat");
  assert.equal(startingMode(kept("research")), "research");
});

test("a Task kept before Auto, a stored Share run and a mode nobody knows read as Auto", () => {
  assert.equal(startingMode(kept("task")), "auto");
  assert.equal(startingMode(kept("share")), "auto");
  assert.equal(startingMode(kept("anything")), "auto");
});
