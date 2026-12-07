// How a run's end is shown (items 1061 and 2096): waiting on the owner, not verified, or as stored.

import assert from "node:assert/strict";
import test from "node:test";

import { asksWhileUnverified, isPartial, isUnverified, outcomeOf } from "../../src/dotagent/server/static/js/runoutcome.js";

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

test("each cause of a goal check has its own end line (item 2502)", () => {
  assert.equal(outcomeOf("failed", "", false, "unmet_evidence"), "unmet");
  assert.equal(outcomeOf("failed", "", false, "provider_refusal"), "refused");
  assert.equal(outcomeOf("failed", "", false, "malformed_verdict"), "malformed");
  assert.equal(outcomeOf("failed", "", false, "unavailable"), "unavailable");
  assert.equal(outcomeOf("failed", "", false, "goal_check_unavailable"), "unavailable");
  assert.equal(isUnverified("failed", "unmet_evidence"), true);
  assert.equal(isUnverified("failed", "provider_refusal"), true);
  assert.equal(outcomeOf("done", "", true, "owner_wait"), "waiting");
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

test("a run stored failed with the reason partial shows partly done, never failed nor not verified (item 2581)", () => {
  assert.equal(outcomeOf("failed", "", false, "partial"), "partial");
  assert.equal(isPartial("failed", "partial"), true);
  assert.equal(isUnverified("failed", "partial"), false);
  // Only the stored reason says it: a done run, and a failed one without it, are not partly done.
  assert.equal(isPartial("done", "partial"), false);
  assert.equal(outcomeOf("failed", "", false, null), "failed");
});

test("an end not verified or partly done that asks the owner for something holds both in one block (item 2837)", () => {
  const needs = "Press Submit in the four tabs.";
  // Every way a run ends not verified, and partly done, as the store keeps them.
  for (const reason of ["unverified", "goal_check_refused", "unmet_evidence", "provider_refusal", "malformed_verdict", "unavailable", "goal_check_unavailable", "partial"]) {
    const outcome = outcomeOf("failed", needs, false, reason);
    assert.equal(asksWhileUnverified(outcome, needs), true, reason);
    // Nothing asked: the status alone stands, as before.
    assert.equal(asksWhileUnverified(outcome, ""), false, reason);
    assert.equal(asksWhileUnverified(outcome, "  \n "), false, reason);
  }
  // A run that waits on the owner says the ask once already, a failure and a done run are no status block.
  assert.equal(asksWhileUnverified(outcomeOf("failed", needs, true, null), needs), false);
  assert.equal(asksWhileUnverified(outcomeOf("failed", "", false, null), needs), false);
  assert.equal(asksWhileUnverified("done", needs), false);
  assert.equal(asksWhileUnverified("cancelled", needs), false);
  assert.equal(asksWhileUnverified("constructor", needs), false);
});
