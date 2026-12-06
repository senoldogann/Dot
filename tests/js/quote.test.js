import assert from "node:assert/strict";
import { test } from "node:test";

import { quoteChipText, quoteForSend, quoteInto, quoteOf, quotedFilesMessage, quotedWords, splitQuote } from "../../src/dotagent/server/static/js/quotebutton.js";

test("a quote starts the draft, each line behind > and a blank line after it", () => {
  assert.equal(quoteInto("", "First line\nSecond line"), "> First line\n> Second line\n\n");
  assert.equal(quoteInto("and you?", "Hello"), "> Hello\n\nand you?");
});

test("a second quote replaces the first and keeps what was typed", () => {
  const once = quoteInto("my words", "One");
  assert.equal(quoteInto(once, "Two"), "> Two\n\nmy words");
});

test("blank runs fold, a long message is cut with an ellipsis, nothing to quote leaves the draft", () => {
  assert.equal(quoteInto("", "a\n\n\n\nb"), "> a\n>\n> b\n\n");
  const long = quoteInto("", "x".repeat(400));
  assert.equal(long, `> ${"x".repeat(279)}…\n\n`);
  assert.equal(quoteInto("keep", "   \n  "), "keep");
});

test("a command and what is typed are read after the quote, and a quote alone says nothing is typed", () => {
  assert.deepEqual(splitQuote("> One\n> Two\n\n/btw why?"), { quote: "One\nTwo", words: "/btw why?" });
  assert.deepEqual(splitQuote("/loop 5m go"), { quote: null, words: "/loop 5m go" });
  assert.equal(splitQuote(quoteInto("", "Hello")).words.trim(), "");
});

test("words that only start with > are words, and a quote is the block with a blank line after it", () => {
  assert.deepEqual(splitQuote(">3 files please"), { quote: null, words: ">3 files please" });
  assert.deepEqual(splitQuote(">= 5\nand more"), { quote: null, words: ">= 5\nand more" });
  assert.deepEqual(splitQuote("> a\n> b"), { quote: null, words: "> a\n> b" });
  assert.deepEqual(splitQuote("> a\n\nmy words"), { quote: "a", words: "my words" });
});

test("a quote is the folded words, the chip shows the first line, and a send puts the marks back", () => {
  assert.equal(quoteOf("  \n"), null);
  assert.equal(quoteOf("Hello\nthere"), "Hello\nthere");
  assert.equal(quoteChipText("Hello\nthere"), "Hello");
  assert.equal(quoteChipText(" \n  Second   line"), "Second line");
  assert.equal(quotedWords("and you?", "Hello"), "> Hello\n\nand you?");
  assert.equal(quotedWords("and you?", null), "and you?");
  assert.equal(quotedWords("", quoteOf("x".repeat(400))), `> ${"x".repeat(279)}…\n\n`);
});

test("a quote leaves typed words that start with > alone, and files with no words keep the quote", () => {
  assert.equal(quoteInto(">3 files please", "Hello"), "> Hello\n\n>3 files please");
  assert.equal(quoteInto(">= 5\nand more", "Hi"), "> Hi\n\n>= 5\nand more");
  assert.equal(quotedFilesMessage("> One\n\n", "See the attached file."), "> One\n\nSee the attached file.");
  assert.equal(quotedFilesMessage("", "See the attached file."), "See the attached file.");
  assert.equal(quotedFilesMessage(">3 files", "See the attached file."), "See the attached file.");
});

// The send the page makes reads the box. While the chip holds a quote, every send that reads it carries the quote
// (Send, a pick of the send's menu, ⌘⇧Enter): what each of them gets is one function's answer (item 2708, #1855).
test("a send reads the words with the chip's quote in front, whichever send it is", () => {
  assert.equal(quoteForSend("my reply", "First\nSecond", 0), "> First\n> Second\n\nmy reply");
  // The send's text is what a draft keeps and what `messageText` reads: the quote splits back off it.
  assert.deepEqual(splitQuote(quoteForSend("my reply", "First\nSecond", 0)), { quote: "First\nSecond", words: "my reply" });
});

test("a quote goes with files alone, and alone it sends nothing", () => {
  assert.equal(quoteForSend("", "First", 1), "> First\n\n");
  assert.equal(quoteForSend("   \n", "First", 0), null);
  assert.equal(quoteForSend("", "First", 0), null);
});

test("with no chip the box is read as it stands", () => {
  assert.equal(quoteForSend("my reply", null, 0), null);
  assert.equal(quoteForSend("my reply", "", 2), null);
});
