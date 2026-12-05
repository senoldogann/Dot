// The run told as a conversation (item 1976): the words the live line says for a call (workstatus.js callPhrase), and the
// time it says beside them (workedFor).

import assert from "node:assert/strict";
import { test } from "node:test";

import { callPhrase, tookWords, waitingPhrase, workedFor } from "../../src/dotagent/server/static/js/workstatus.js";

test("a call is said in plain words, never by a tool's name (owner 2026-11-27)", () => {
  assert.equal(callPhrase("web_search", { query: "gistsmith contact" }), "Searching the web for “gistsmith contact”");
  assert.equal(callPhrase("read_file", { path: "/Users/x/README.md" }), "Reading README.md");
  assert.equal(callPhrase("shell", {}), "Running a command");
  assert.equal(callPhrase("code_run", { code: "print(1)" }), "Working");
  assert.equal(callPhrase("list_dir", { path: "." }), "Working");
});

test("work handed to a helper is said in plain words with its short title, never delegate or subagent (item 2002)", () => {
  const goal = { goal: "Check the dentist's free slots. Then say which suit." };
  assert.equal(callPhrase("delegate", goal), "Handed to a helper: Check the dentist's free slots");
  assert.equal(callPhrase("delegate", {}), "Handed to a helper");
  for (const args of [goal, {}]) {
    assert.doesNotMatch(callPhrase("delegate", args), /delegat|subagent|child/i);
  }
});

test("the time is in seconds under a minute and in whole minutes after", () => {
  assert.equal(workedFor(0), "0 s");
  assert.equal(workedFor(59.9), "59 s");
  assert.equal(workedFor(61), "1 min");
  assert.equal(workedFor(3 * 60 + 59), "3 min");
});

test("a finished run's fold says how long the work took, as Dot Next's does (item 2662)", () => {
  assert.equal(tookWords(0), "0s");
  assert.equal(tookWords(14), "14s");
  assert.equal(tookWords(134), "2m 14s");
  assert.equal(tookWords(60), "1m 0s");
  assert.equal(tookWords(3600 + 47 * 60 + 23), "1h 47m 23s");
  // Past ten hours the seconds are left out (Dot Next's DurationParts.showsSeconds).
  assert.equal(tookWords(12 * 3600 + 5 * 60), "12h 5m");
});

test("a step that waits on something says what, and any other step none (item 1909)", () => {
  assert.equal(waitingPhrase("wait_until", { command: "gh pr view 554" }), "Waiting · gh pr view 554");
  assert.equal(waitingPhrase("wait_until", { url: "https://example.com/health" }), "Waiting · https://example.com/health");
  assert.equal(waitingPhrase("shell", { command: "sleep 6" }), "");
  assert.equal(waitingPhrase("read_file", { path: "README.md" }), "");
});
