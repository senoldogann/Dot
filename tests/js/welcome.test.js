// Dot's welcome on an empty home (item 2184): the greeting's pieces as they stream, their pauses, and the starters drawn
// from what is set up.

import assert from "node:assert/strict";
import { test } from "node:test";

import { chunkPauses, homeIsEmpty, startersOf, wordChunks } from "../../src/dotagent/server/static/js/welcomewords.js";

const TEXT = "Hi Ada! I'm Dot. I work for you, even while you're away. Let's get started — what would you like me to do?";

test("the pieces of the greeting are its words, and joined they are the greeting", () => {
  const chunks = wordChunks(TEXT);
  assert.equal(chunks.join(""), TEXT);
  assert.deepEqual(chunks.slice(0, 3), ["Hi ", "Ada! ", "I'm "]);
  assert.equal(chunks.length, TEXT.split(" ").length);
  assert.deepEqual(wordChunks(""), []);
  assert.equal(wordChunks("  Merhaba!  Ben Dot.").join(""), "  Merhaba!  Ben Dot.");
});

test("the stream pauses longer after a sentence's end and a dash than after a comma, and least after a word", () => {
  const chunks = wordChunks(TEXT);
  const pauses = chunkPauses(chunks);
  const at = (word) => pauses[chunks.findIndex((chunk) => chunk.trim() === word)];
  assert.equal(pauses.length, chunks.length);
  assert.ok(at("Ada!") > at("you,"));
  assert.ok(at("—") === at("Ada!"));
  assert.ok(at("you,") > at("work"));
  // The whole greeting is in within a few seconds.
  assert.ok(pauses.reduce((sum, pause) => sum + pause, 0) < 3000);
});

const steps = (done) => ({ steps: ["name", "passwords", "imessage", "phone", "apps", "chat"].map((id) => ({ id, done: done.includes(id) })) });
const ids = (starters) => starters.map((starter) => starter.id);

test("a Dot started afresh offers the setup that matters, and one starter that fills the composer", () => {
  const starters = startersOf(steps([]), false);
  assert.deepEqual(ids(starters), ["google", "passwords", "phone", "downloads"]);
  assert.ok(starters.slice(0, 3).every((starter) => starter.href !== null && starter.prompt === null));
  assert.equal(starters[3].href, null);
});

test("with Google ready the inbox and the day come first, and what is set up is not offered", () => {
  assert.deepEqual(ids(startersOf(steps(["passwords", "phone"]), true)), ["mail", "calendar", "downloads", "abilities"]);
  assert.deepEqual(ids(startersOf(steps(["phone"]), true)), ["passwords", "mail", "calendar", "downloads"]);
});

test("connections that could not be read offer neither Google's prompts nor its setup", () => {
  assert.deepEqual(ids(startersOf(steps(["passwords", "phone"]), null)), ["downloads", "abilities"]);
});

test("the home is empty until there is a chat", () => {
  assert.equal(homeIsEmpty(steps([])), true);
  assert.equal(homeIsEmpty(steps(["chat"])), false);
});
