// A helper's late report (helperreport.js, item 2899): drawn from its event's fields, and, for an event written before
// them, from the note's words with every word meant for the model taken out. DotNext's `helperReportWords` does the same.

import assert from "node:assert/strict";
import { test } from "node:test";

import { helperReportFrom, helperReportOf, reportWords } from "../../src/dotagent/server/static/js/helperreport.js";

// The owner's note of 2026-12-08 (the group chat "X Growth Team"), the report trimmed.
const LATE_REPLY = [
  "[system note] The agent X Radar kept working in the background and its reply came late. Its report reached you as this note, not as the result of a call, so no plan step was marked by it.",
  'X Radar (run run_mx9a1_5bd3) ended as done after 12 steps.\n<agent_reply nonce="3fb1f238564eb38e" run="run_mx9a1_5bd3">',
  "@Dot: three accounts moved this week.\n\n- @a gained 4k\n- @b lost 1k",
  '</agent_reply nonce="3fb1f238564eb38e">',
  "Still working in this chat: Writer. Do not write your final message to the owner yet: say in one line who is back.",
].join("\n");
const WRAPPER = /\[system note\]|run_mx9a1|<\/?agent_reply|<\/?delegate_content|nonce=|ended as done|Still working/;

test("the event's fields are the report and its author", () => {
  const data = { source: "helper_report", report: "@Dot: done.", agent_id: "agt_1", agent_name: "X Radar", text: LATE_REPLY };
  assert.deepEqual(helperReportOf(data), { report: "@Dot: done.", agentId: "agt_1", agentName: "X Radar", group: false });
  assert.deepEqual(helperReportFrom(data, LATE_REPLY), { report: "@Dot: done.", agentId: "agt_1", agentName: "X Radar", group: false });
  assert.deepEqual(helperReportOf({ source: "helper_report", report: "Found 12.", agent_id: null, agent_name: null }), {
    report: "Found 12.",
    agentId: null,
    agentName: null,
    group: false,
  });
});

test("no fields means no report: any other steer, and an event written before the fields", () => {
  assert.equal(helperReportOf({ source: "work_report", report: "x" }), null);
  assert.equal(helperReportOf({ source: "helper_report", text: LATE_REPLY }), null);
});

test("a late reply written before the fields shows its report alone, never the note's words to the model", () => {
  const words = reportWords(LATE_REPLY);
  assert.equal(words, "@Dot: three accounts moved this week.\n\n- @a gained 4k\n- @b lost 1k");
  assert.doesNotMatch(words, WRAPPER);
  assert.equal(helperReportFrom({ source: "helper_report" }, LATE_REPLY).report, words);
});

test("an unfenced reply, a plain helper's report and a cut helper's note lose their words to the model as well", () => {
  const unfenced = [
    "[system note] The agent Scout kept working in the background and its reply came late. Its report reached you as this note, not as the result of a call, so no plan step was marked by it.",
    "Scout (run run_s1) ended as done after 3 steps.",
    "Found 12 leads.",
    "No other agent works in this chat now: put the answers together and end with your one message to the owner.",
  ].join("\n");
  assert.equal(reportWords(unfenced), "Found 12 leads.");
  const helper = [
    "[system note] A helper that kept working in the background ended. Its report reached you as this note, not as the result of a call, so no plan step was marked by it.",
    "Delegated run run_h on ollama:x ended as done after 4 steps.",
    "Found 12 items.\n\nVerification: ran the scan.",
    "It was started for plan step 3, which stays as it is: read the report, check it, and mark the step yourself if it holds.",
  ].join("\n");
  assert.equal(reportWords(helper), "Found 12 items.\n\nVerification: ran the scan.");
  // The plan step's line and the lead's line both follow a bot's reply to a message that came with a step.
  const both = `${unfenced}\nIt was started for plan step 2, which stays as it is: read the report, check it, and mark the step yourself if it holds.`;
  assert.equal(reportWords(both), "Found 12 leads.");
  const cut = "[system note] A helper that kept working in the background did not fail: a restart of Dot cut it off.\nDelegated run run_h on m ended as cancelled after 2 steps.\nStopped: the daemon shut down.";
  assert.equal(reportWords(cut), "Stopped: the daemon shut down.");
  const delegated = '[system note] A helper ended.\n<delegate_content nonce="15a9" run="run_h">\nMost directories now show it.\n</delegate_content nonce="15a9">';
  assert.equal(reportWords(delegated), "Most directories now show it.");
});

test("a text with none of the marks is kept whole, and a bare system note loses only its own line", () => {
  assert.equal(reportWords("  A plain note.  "), "A plain note.");
  assert.equal(reportWords("[system note] Something happened.\nIt went on."), "It went on.");
  assert.equal(reportWords("[system note] Only a line."), "");
});

test("a member's reply in a group chat says so, and a report written before the field does not", () => {
  const data = { source: "helper_report", report: "@Dot: done.", agent_id: "agt_1", agent_name: "X Radar", group: true };
  assert.equal(helperReportOf(data)?.group, true);
  assert.equal(helperReportOf({ ...data, group: false })?.group, false);
  assert.equal(helperReportOf({ ...data, group: undefined })?.group, false);
  assert.equal(helperReportFrom({ source: "helper_report", group: true }, LATE_REPLY).group, false);
});
