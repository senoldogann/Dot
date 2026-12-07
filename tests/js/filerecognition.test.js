// The rules that say which words name a file are the web's and Dot Next's both: `tests/fixtures/file_recognition.json`
// holds the texts and the parts each must give, and ios/DotEngine's AnswerReferencesTests reads the same file (item 2847).

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { fileParts } from "../../src/dotagent/server/static/js/filenames.js";

const FIXTURE = JSON.parse(readFileSync(new URL("../fixtures/file_recognition.json", import.meta.url), "utf8"));

test("the shared fixture has cases for links with spaces and tags with suffixes", () => {
  const names = FIXTURE.cases.map((c) => c.name);
  assert.ok(names.some((name) => name.includes("path with spaces")));
  assert.ok(names.some((name) => name.includes("folder tag")));
});

for (const fixture of FIXTURE.cases) {
  test(`file recognition: ${fixture.name}`, () => {
    const parts = fileParts(fixture.text).map((part) => (part.type === "text" ? part.value : { path: part.path, label: part.label, written: part.written }));
    assert.deepEqual(parts, fixture.parts);
  });
}
