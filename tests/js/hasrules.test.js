// No `:has()` outside the subject of its selector in the web UI's style sheets (item 2202). Chromium keeps the parts
// that follow a `:has()` (`.card-head:has(…) > .grow`, `html:has(…) .toggle`, `summary:has(…)::marker`) in one set for
// the whole page and applies it to the page's elements each time a change of the page may change what a `:has()`
// matches. A streaming answer changes the page at every word: with such rules (45 of them), styling took 31 s of a 111 s
// stream on a phone-sized page, 3 to 4 s once they were gone. A rule tells the parts by their siblings (`.grow:has(~ .hint)`,
// `.crumb ~ .heading`), by an attribute the script sets when the state changes (`data-joins`, `data-steps`), or by a
// custom property the `:has()` subject sets and the part reads (`--joined-below`).

import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

/** `text` cut at the characters of `cuts` that stand outside any parentheses or brackets. */
function splitTop(text, cuts) {
  const parts = [];
  let depth = 0;
  let part = "";
  for (const char of text) {
    if (char === "(" || char === "[") {
      depth += 1;
    } else if (char === ")" || char === "]") {
      depth -= 1;
    }
    if (depth === 0 && cuts.includes(char)) {
      parts.push(part);
      part = "";
      continue;
    }
    part += char;
  }
  parts.push(part);
  return parts;
}

/** Whether a selector list holds a `:has()` in a compound before its subject's, or before a pseudo-element of it. */
function hasOutsideSubject(selectors) {
  return splitTop(selectors, ",").some((selector) => {
    const compounds = splitTop(selector.trim(), " >+~").filter((part) => part.trim() !== "");
    const subject = compounds.at(-1) ?? "";
    const beforeSubject = compounds.slice(0, -1).some((compound) => compound.includes(":has("));
    const pseudoAfterHas = subject.includes(":has(") && splitTop(subject, ":").slice(1).some((piece, index, pieces) => piece === "" && index + 1 < pieces.length);
    return beforeSubject || pseudoAfterHas;
  });
}

const CSS_DIR = new URL("../../src/dotagent/server/static/css/", import.meta.url).pathname;

/** The selectors of every style rule of `text`, with the line each starts on. */
function selectorsOf(text) {
  const bare = text.replace(/\/\*[\s\S]*?\*\//g, (comment) => comment.replace(/[^\n]/g, " "));
  const found = [];
  for (const match of bare.matchAll(/([^{};]+)\{/g)) {
    const prelude = match[1].trim();
    if (prelude === "" || prelude.startsWith("@") || /^(from|to|\d+%)/.test(prelude)) {
      continue;
    }
    const line = bare.slice(0, match.index + match[1].indexOf(prelude)).split("\n").length;
    found.push({ prelude: prelude.replace(/\s+/g, " "), line });
  }
  return found;
}

test("no style sheet holds a :has() outside the subject of its selector", () => {
  const offending = [];
  for (const name of readdirSync(CSS_DIR).filter((file) => file.endsWith(".css"))) {
    for (const { prelude, line } of selectorsOf(readFileSync(join(CSS_DIR, name), "utf8"))) {
      if (hasOutsideSubject(prelude)) {
        offending.push(`${name}:${line}: ${prelude}`);
      }
    }
  }
  assert.deepEqual(offending, []);
});

test("a :has() in the subject passes, one before a combinator or a pseudo-element does not", () => {
  assert.equal(hasOutsideSubject(".card-head > .grow:has(~ .hint)"), false);
  assert.equal(hasOutsideSubject(".a:not(:has(> .b)), .c"), false);
  assert.equal(hasOutsideSubject(".dock > .asks:not([hidden]) ~ .composer"), false);
  assert.equal(hasOutsideSubject(".card-head:has(> .grow) > .grow"), true);
  assert.equal(hasOutsideSubject("html:has(.x) .toggle"), true);
  assert.equal(hasOutsideSubject(".a, .b:has(.c) + .d"), true);
  assert.equal(hasOutsideSubject("summary:has(> .chev)::-webkit-details-marker"), true);
});
