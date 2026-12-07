// A work order that came back to the run that gave it (workreport.js, item 2451): its fields are read from the steer event,
// and its line says who did what and how it ended, as DotNext's `workReportHead` says it.

import assert from "node:assert/strict";
import { test } from "node:test";

import { workReportHead, workReportOf } from "../../src/dotagent/server/static/js/workreport.js";

// A copy of the owner's note of 2026-12-02 (run_mx69rxvy_441712), the report trimmed.
const NOTE = {
  text: '[Note from Dot: work order wo_mx6bz5kt_f648ad ("How a local voice session can be a Dot chat, and how Dot\'s SVG character is driven"), attempt 1 by Research Desk, ended as done and waits for your review. Judge its answer against what done means with review_work.]\n<agent_reply nonce="791ac87582117c69">\nThe research file is at `docs/research/local-voice/dot-integration.md`.\n</agent_reply nonce="791ac87582117c69">',
  files: [],
  vouches: false,
  tainted: true,
  reaction: "note",
  of_dot: true,
};
const FIELDS = {
  source: "work_report",
  order_id: "wo_mx6bz5kt_f648ad",
  order_title: "How a local voice session can be a Dot chat, and how Dot's SVG character is driven",
  agent: "Research Desk",
  ended_as: "done",
  report: "The research file is at `docs/research/local-voice/dot-integration.md`.",
};

test("a work order's note is read from its fields, never from its words to the model", () => {
  assert.deepEqual(workReportOf({ ...NOTE, ...FIELDS }), {
    orderTitle: "How a local voice session can be a Dot chat, and how Dot's SVG character is driven",
    agent: "Research Desk",
    agentId: null,
    endedAs: "done",
    report: "The research file is at `docs/research/local-voice/dot-integration.md`.",
    tainted: true,
    attemptRunId: null,
  });
});

test("a report names the attempt's run whose end it tells, and none when it was written before the field or stuck", () => {
  // The owner's shot of 2026-12-04 (item 2588): the report of wo_mx8306yp_3f48ad stands for run_mx8306yr_b1241c's end.
  assert.equal(workReportOf({ ...NOTE, ...FIELDS, attempt_run_id: "run_mx8306yr_b1241c" })?.attemptRunId, "run_mx8306yr_b1241c");
  assert.equal(workReportOf({ ...NOTE, ...FIELDS, ended_as: "stuck", attempt_run_id: null })?.attemptRunId, null);
  assert.equal(workReportOf({ ...NOTE, ...FIELDS })?.attemptRunId, null);
});

test("a report names the bot that worked on it, whose face its line wears (item 2760); none before the field", () => {
  assert.equal(workReportOf({ ...NOTE, ...FIELDS, agent_id: "agent_research" })?.agentId, "agent_research");
  assert.equal(workReportOf({ ...NOTE, ...FIELDS })?.agentId, null);
});

test("a note written before the fields, and any other steer, is no work order", () => {
  assert.equal(workReportOf(NOTE), null);
  assert.equal(workReportOf({ ...NOTE, source: "helper_report", helper_run_id: "run_h" }), null);
  assert.equal(workReportOf({ ...NOTE, source: "work_report", agent: "Research Desk" }), null);
});

test("the line names the agent, the order's title and how it ended, and that it waits for review", () => {
  const report = workReportOf({ ...NOTE, ...FIELDS });
  assert.ok(report !== null);
  assert.equal(
    workReportHead(report),
    "Research Desk finished: How a local voice session can be a Dot chat, and how Dot's SVG character is driven · waits for review",
  );
  assert.equal(workReportHead({ ...report, endedAs: "failed", orderTitle: "Short" }), "Research Desk failed: Short · waits for review");
  assert.equal(workReportHead({ ...report, endedAs: "stuck", orderTitle: "Short" }), "Research Desk is stuck: Short · waits for review");
  // A long title is clipped, so the line stays a line.
  assert.ok(workReportHead({ ...report, orderTitle: "word ".repeat(60) }).includes("…"));
});
