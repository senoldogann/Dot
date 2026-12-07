// Which words of a message name a file, in every form the owner meets (item 2781): the rules prose.js and tools.js draw.

import assert from "node:assert/strict";
import { test } from "node:test";

import { fileParts, fileWordMatches, linkedFile, namesFile, stepFiles } from "../../src/dotagent/server/static/js/filenames.js";

/** The files `text` names, as the paths the buttons would carry. */
function filesIn(text) {
  return fileParts(text)
    .filter((part) => part.type === "file")
    .map((part) => part.path);
}

test("a path in code is a file in every form: absolute, from home, relative, with spaces", () => {
  assert.ok(namesFile("/Users/owner/Desktop/report.pdf"));
  assert.ok(namesFile("~/Documents/notes.md"));
  assert.ok(namesFile("notes/plan.md"));
  assert.ok(namesFile("~/Desktop/My Notes/voice memo.m4a"));
  assert.ok(namesFile("notes/Q3 report.pdf"));
  assert.ok(namesFile("Q3 report.pdf"));
  assert.ok(namesFile("clip.WEBM"));
  assert.ok(namesFile("sound.aiff"));
});

test("code that is no file stays code", () => {
  assert.ok(!namesFile("os.path"));
  assert.ok(!namesFile("python main.py"));
  assert.ok(!namesFile("npm run build"));
  assert.ok(!namesFile("x".repeat(401) + ".md"));
});

test("words name documents, pictures, videos and sounds, and a spaced folder is part of the path", () => {
  assert.deepEqual(filesIn("Listen to memo.m4a, watch demo.webm or open shot.png."), ["memo.m4a", "demo.webm", "shot.png"]);
  assert.deepEqual(filesIn("The path is ~/Library/Application Support/Dot/workspace/plan.md today"), ["~/Library/Application Support/Dot/workspace/plan.md"]);
  assert.deepEqual(filesIn("Node.js and example.com are no files"), []);
  assert.equal(fileWordMatches("see report.pdf").length, 1);
});

test("a file tagged with # opens whatever its suffix, but a hash tag is no file", () => {
  assert.deepEqual(filesIn("See #notes/plan.kt and #README.md, not #v1.2 or #1912."), ["notes/plan.kt", "README.md"]);
  const [tag] = fileWordMatches("#notes/plan.md");
  assert.deepEqual(tag, { index: 1, length: 13, path: "notes/plan.md" });
  assert.deepEqual(fileParts("#notes/plan.md").map((part) => (part.type === "text" ? part.value : part.path)), ["#", "notes/plan.md"]);
});

test("a link whose address is a file opens it under the link's own words", () => {
  const parts = fileParts("Read [the report](~/Desktop/report.pdf) and [the plan](<docs/My plan.md>).");
  const files = parts.filter((part) => part.type === "file");
  assert.deepEqual(
    files.map((part) => [part.label, part.path, part.written]),
    [
      ["the report", "~/Desktop/report.pdf", "[the report](~/Desktop/report.pdf)"],
      ["the plan", "docs/My plan.md", "[the plan](<docs/My plan.md>)"],
    ],
  );
  assert.deepEqual(parts.filter((part) => part.type === "text").map((part) => part.value), ["Read ", " and ", "."]);
});

test("a link to the web or to no file is left alone", () => {
  assert.equal(linkedFile("https://example.com/report.pdf"), null);
  assert.equal(linkedFile("mailto:a@b.com"), null);
  assert.equal(linkedFile("#section"), null);
  assert.equal(linkedFile("file:///Users/me/a.md"), "/Users/me/a.md");
  assert.equal(linkedFile("~/Desktop/Q3%20report.pdf"), "~/Desktop/Q3 report.pdf");
  assert.deepEqual(filesIn("[docs](https://example.com/a.md)"), []);
});

test("a text that names no file is one plain piece", () => {
  assert.deepEqual(fileParts("Nothing here."), [{ type: "text", value: "Nothing here." }]);
  assert.deepEqual(fileParts(""), [{ type: "text", value: "" }]);
});

test("a step names the path it was given and the files its result says it made, each once", () => {
  assert.deepEqual(stepFiles("notes/plan.md", "", 4), ["notes/plan.md"]);
  assert.deepEqual(stepFiles(null, "Reading config.json\nSaved recording to ~/Desktop/call.m4a\nexported report.pdf\nSaved report.pdf", 4), ["~/Desktop/call.m4a", "report.pdf"]);
  assert.deepEqual(stepFiles(null, "Saved a.md, b.md and c.md", 2), ["a.md", "b.md"]);
  assert.deepEqual(stepFiles(null, "a.md\nb.md\nc.md", 4), [], "a listing is no result that made a file");
  assert.deepEqual(stepFiles("  ", "", 4), []);
});
