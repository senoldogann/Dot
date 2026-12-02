// The pictures a run made stand in one strip under its answer once it ended (item 2432): those `generate_image` gave
// back, its helpers' too, in the order they were made, each once; never a picture the run only read, nor a screenshot.

import assert from "node:assert/strict";
import { test } from "node:test";

import { madePictures } from "../../src/dotagent/server/static/js/tools.js";

function result(runId, ts, tool, ok, images) {
  return { run_id: runId, ts, kind: "tool_result", data: { call_id: `c${ts}`, tool, ok, images } };
}

function finished(runId, ts) {
  return { run_id: runId, ts, kind: "run_finished", data: { status: "done", result: "Three cards are ready." } };
}

// A run that made two cards, read one of them back, took a screenshot, failed one picture and made the first again.
const made = [
  result("run_a", 10, "generate_image", true, ["a.png"]),
  result("run_a", 11, "read_file", true, ["a.png", "read.png"]),
  result("run_a", 12, "browser_screenshot", true, ["shot.png"]),
  result("run_a", 13, "generate_image", false, ["broken.png"]),
  result("run_a", 14, "generate_image", true, ["b.png"]),
  result("run_a", 15, "generate_image", true, ["a.png"]),
];

test("only the pictures the run made, in the order they were made, each once, once it ended", () => {
  assert.deepEqual(madePictures("run_a", made), [], "none while the run works");
  assert.deepEqual(madePictures("run_a", [...made, finished("run_a", 20)]), ["a.png", "b.png"]);
  assert.deepEqual(madePictures("run_a", [...made, finished("run_h", 20)]), [], "a helper's end is not the run's");
});

test("a helper's pictures stand among the run's in the order they were made", () => {
  const events = [
    result("run_a", 10, "generate_image", true, ["a.png"]),
    result("run_a", 14, "generate_image", true, ["b.png"]),
    // Read after the run's own: made between the two.
    result("run_h", 12, "generate_image", true, ["h.png"]),
    finished("run_h", 13),
    finished("run_a", 20),
  ];
  assert.deepEqual(madePictures("run_a", events), ["a.png", "h.png", "b.png"]);
});

test("a result with no pictures, or with names that are not text, adds nothing", () => {
  const events = [
    { run_id: "run_a", ts: 10, kind: "tool_result", data: { tool: "generate_image", ok: true } },
    result("run_a", 11, "generate_image", true, [7, "c.png"]),
    finished("run_a", 20),
  ];
  assert.deepEqual(madePictures("run_a", events), ["c.png"]);
});
