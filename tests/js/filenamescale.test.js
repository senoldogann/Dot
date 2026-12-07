// What it costs to find the files in a long text (item 2843): a listing of thousands of paths, the tags and links among
// them, and a line of unclosed brackets. The overlap checks rescanned the growing list of matches for every path, and the
// link pattern read every `[` of a line to its `]` again, so a long listing took a time that grew with the square of its
// length. Each of these took 3 to 20 seconds then; the bound is a hundred times what they take now, so a slow machine
// does not fail it and a rescan does.

import assert from "node:assert/strict";
import { test } from "node:test";

import { fileParts, fileWordMatches, stepFiles } from "../../src/dotagent/server/static/js/filenames.js";

const BOUND_MS = 2000;

/** How long `work` takes, in milliseconds, and what it returned. */
function timed(work) {
  const start = performance.now();
  const result = work();
  return { result, ms: performance.now() - start };
}

test("a long file listing is read in one pass: plain paths, tags and links", () => {
  const lines = 12000;
  const listing = Array.from({ length: lines }, (_, i) => `- ~/Documents/reports/q${i}-summary.pdf, notes/plan${i}.md #docs/tag${i}.txt [the log ${i}](<~/My Notes/log ${i}.md>)`).join("\n");
  const { result: parts, ms } = timed(() => fileParts(listing));
  const files = parts.filter((part) => part.type === "file");
  // Four files a line, in the order they were written, each its own button; the words between them are kept.
  assert.equal(files.length, lines * 4);
  assert.deepEqual(files.slice(0, 4).map((file) => file.path), ["~/Documents/reports/q0-summary.pdf", "notes/plan0.md", "docs/tag0.txt", "~/My Notes/log 0.md"]);
  assert.equal(files[4 * 11999 + 3].path, "~/My Notes/log 11999.md");
  assert.equal(files[3].written, "[the log 0](<~/My Notes/log 0.md>)");
  // Nothing is lost or repeated: the pieces, a file as its link as written or the words it shows, are the listing.
  assert.equal(parts.map((part) => (part.type === "text" ? part.value : (part.written ?? part.label))).join(""), listing);
  assert.ok(ms < BOUND_MS, `${ms.toFixed(0)} ms for ${lines} lines`);
});

test("a long listing of plain paths, which have no tag or link to overlap, is read in one pass", () => {
  const listing = Array.from({ length: 30000 }, (_, i) => `see report${i}.pdf`).join("\n");
  const { result: found, ms } = timed(() => fileWordMatches(listing));
  assert.equal(found.length, 30000);
  assert.deepEqual(found.map((file) => file.path).slice(-1), ["report29999.pdf"]);
  assert.ok(ms < BOUND_MS, `${ms.toFixed(0)} ms`);
  // A tool's result of as many lines is read in one pass too.
  const { result: made, ms: stepMs } = timed(() => stepFiles(null, listing.replaceAll("see", "saved"), 4));
  assert.equal(made.length, 4);
  assert.ok(stepMs < BOUND_MS, `${stepMs.toFixed(0)} ms`);
});

test("a line of unclosed brackets is no longer than a line of any other characters to read", () => {
  for (const text of ["[a".repeat(80000), "[a](".repeat(40000), `${"[a] ".repeat(40000)}(x)`]) {
    const { result, ms } = timed(() => fileParts(text));
    assert.equal(result.filter((part) => part.type === "file").length, 0);
    assert.ok(ms < BOUND_MS, `${ms.toFixed(0)} ms for ${text.length} characters`);
  }
});

test("a tag inside a link's label is the link's file, and the other files stand as they did", () => {
  // The link comes first and holds the tag, so the tag is no second file; a path with a spaced folder stays whole.
  const text = "[#docs/a.txt](~/My Notes/a.txt) then #docs/b.txt and ~/My Notes/c.md and [x](https://example.com/d.pdf)";
  const files = fileParts(text).filter((part) => part.type === "file");
  assert.deepEqual(files.map((file) => file.path), ["~/My Notes/a.txt", "docs/b.txt", "~/My Notes/c.md"]);
});
