// A renewal of the run's Claude Code session has its row (issue 1864): the step the move came at when the event has one
// (`at_step`), and one line without it for a renewal as a run starts (`at_step: null`) and for every event written before
// `at_step` existed. Dot Next's `Transcript.swift` reads both shapes the same way.

import assert from "node:assert/strict";
import { test } from "node:test";

import { TR } from "../../src/dotagent/server/static/js/lang/tr.js";
import { renewalWords } from "../../src/dotagent/server/static/js/renewalwords.js";

test("a renewal at a step says the step, and one with no step still has its row", () => {
  assert.equal(renewalWords({ at_step: 7 }), "Claude Code's session was renewed at step 7; the task goes on in a new one.");
  assert.equal(renewalWords({}), "Claude Code's session was renewed; the task goes on in a new one.");
  // A renewal as a run starts writes `at_step: null` (`renew.py`), and an event written before `at_step` has no key.
  assert.equal(renewalWords({ at_step: null }), "Claude Code's session was renewed; the task goes on in a new one.");
  // Step 0 is a step: only a missing or null `at_step` is none.
  assert.equal(renewalWords({ at_step: 0 }), "Claude Code's session was renewed at step 0; the task goes on in a new one.");
});

test("the row's Turkish says both shapes too", () => {
  assert.equal(TR["timeline.sessionRenewed"], "Claude Code oturumu yenilendi; görev yeni bir oturumda sürüyor.");
  assert.equal(TR["timeline.sessionRenewedAt"], "Claude Code oturumu {step}. adımda yenilendi; görev yeni bir oturumda sürüyor.");
});
