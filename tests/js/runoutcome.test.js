// How a run's end is shown (items 1061 and 2096): waiting on the owner, not verified, or as stored.

import assert from "node:assert/strict";
import test from "node:test";

import { asksWhileUnverified, endAlertStatus, isCheckTrouble, isPartial, isUnverified, outcomeOf, shownStatus } from "../../src/dotagent/server/static/js/runoutcome.js";

test("a run stored failed with the reason unverified shows not verified, whatever it needs", () => {
  assert.equal(outcomeOf("failed", "", false, "unverified"), "unverified");
  assert.equal(outcomeOf("failed", "Sign in to the shop.", true, "unverified"), "unverified");
  assert.equal(isUnverified("failed", "unverified"), true);
});

test("a run whose end the goal check did not accept shows not verified, not failed (item 2249)", () => {
  assert.equal(outcomeOf("failed", "", false, "goal_check_refused"), "unverified");
  assert.equal(isUnverified("failed", "goal_check_refused"), true);
  // Not the check's own trouble, which is no end the owner reads (item 2981).
  assert.equal(isUnverified("failed", "goal_check_unavailable"), false);
});

test("a goal check that found the evidence not enough keeps its end line (item 2502)", () => {
  assert.equal(outcomeOf("failed", "", false, "unmet_evidence"), "unmet");
  assert.equal(isUnverified("failed", "unmet_evidence"), true);
  assert.equal(outcomeOf("done", "", true, "owner_wait"), "waiting");
});

test("a run the goal check's own trouble ended is a plain finished answer (item 2981)", () => {
  for (const reason of ["unavailable", "goal_check_unavailable", "provider_refusal", "malformed_verdict"]) {
    assert.equal(outcomeOf("failed", "", false, reason), "done", reason);
    assert.equal(shownStatus("failed", reason), "done", reason);
    assert.equal(isCheckTrouble("failed", reason), true, reason);
    assert.equal(isUnverified("failed", reason), false, reason);
    // What it asks of the owner is not told under "Not verified" either.
    assert.equal(asksWhileUnverified(outcomeOf("failed", "Press Submit.", false, reason), "Press Submit."), false, reason);
    // A run that asks the owner something waits on them, as the phone ends it ("Waiting for you"), and not a done
    // answer with an ask block (item 2981).
    assert.equal(outcomeOf("failed", "Press Submit.", false, reason), "waiting", reason);
    assert.equal(outcomeOf("failed", "  ", false, reason), "done", reason);
  }
  // Only the store's failed end carries the reason, and a real outcome is never hidden.
  assert.equal(isCheckTrouble("done", "malformed_verdict"), false);
  assert.equal(shownStatus("failed", "unmet_evidence"), "failed");
  assert.equal(shownStatus("failed", "goal_check_refused"), "failed");
  assert.equal(shownStatus("failed", "stalled"), "failed");
  assert.equal(shownStatus("cancelled", null), "cancelled");
  assert.equal(outcomeOf("failed", "", false, "limit"), "failed");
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
  for (const reason of ["unverified", "goal_check_refused", "unmet_evidence", "partial"]) {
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


test("a quiet background look stays finished in its chat without a Done notification", () => {
  assert.equal(endAlertStatus({ status: "done", quiet_background_look: true }), null);
  assert.equal(endAlertStatus({ status: "done" }), "done");
  assert.equal(endAlertStatus({ status: "done", quiet_background_look: "true" }), "done");
  assert.equal(endAlertStatus({ status: "done", goal_blocked: true, quiet_background_look: true }), "blocked");
  assert.equal(endAlertStatus({ status: "failed", quiet_background_look: true }), "failed");
  assert.equal(endAlertStatus({ status: "cancelled" }), null);
});
