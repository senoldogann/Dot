// How a run's end is shown (items 1061 and 2096): waiting on the owner, not verified, or as stored.

import assert from "node:assert/strict";
import test from "node:test";

import { isUnverified, outcomeOf } from "../../src/dotagent/server/static/js/runoutcome.js";

test("a run stored failed with the reason unverified shows not verified, whatever it needs", () => {
  assert.equal(outcomeOf("failed", "", false, "unverified"), "unverified");
  assert.equal(outcomeOf("failed", "Sign in to the shop.", true, "unverified"), "unverified");
  assert.equal(isUnverified("failed", "unverified"), true);
});

test("a run whose end the goal check did not accept shows not verified, not failed (item 2249)", () => {
  assert.equal(outcomeOf("failed", "", false, "goal_check_refused"), "unverified");
  assert.equal(isUnverified("failed", "goal_check_refused"), true);
  assert.equal(isUnverified("failed", "goal_check_unavailable"), true);
});

test("any other end shows as before", () => {
  assert.equal(outcomeOf("failed", "", false, "failed"), "failed");
  assert.equal(outcomeOf("failed", "", false, null), "failed");
  assert.equal(outcomeOf("failed", "Approve the mail.", false, undefined), "waiting");
  assert.equal(outcomeOf("done", "", false, null), "done");
  // A reason without a failed status is not read: only the store's own failed end carries it.
  assert.equal(outcomeOf("done", "", false, "unverified"), "done");
  assert.equal(isUnverified("cancelled", "unverified"), false);
  // A run the daemon ended waiting on the owner (item 2070) waits, done as it is stored.
  assert.equal(outcomeOf("done", "", true, null), "waiting");
});
