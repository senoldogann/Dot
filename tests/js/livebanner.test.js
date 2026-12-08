// The banner over Watch's live screen (item 2936): which cards it speaks of and the one line it says.

import assert from "node:assert/strict";
import test from "node:test";

import { askLine, bannerOf, waitingOnOwner } from "../../src/dotagent/server/static/js/livebanner.js";

const ask = (id, severity, summary, createdAt, extra = {}) => ({ id, severity, summary, status: "pending", created_at: createdAt, args: {}, ...extra });

test("only the cards that wait on the owner are spoken of, the newest first", () => {
  const records = [ask("a", "question", "Which?", 1), ask("b", "handoff", "Solve it", 3), { ...ask("c", "high", "Run it", 5), status: "approved" }, ask("d", "high", "Push", 2)];
  assert.deepEqual(waitingOnOwner(records).map((record) => record.id), ["b", "d", "a"]);
  assert.deepEqual(waitingOnOwner([{ ...ask("x", "high", "Run it", 5), status: "denied" }]), []);
});

test("the line is a question's own words, or the step's without the policy's reason, one line and cut", () => {
  assert.equal(askLine(ask("a", "question", "ignored", 1, { args: { question: "Which colour?\nBlue or green." } })), "Which colour?");
  assert.equal(askLine(ask("b", "handoff", "Solve the captcha on example.com", 1)), "Solve the captcha on example.com");
  assert.equal(askLine(ask("c", "high", "Run: sudo -n true — aggressive preset still asks for: privilege", 1)), "Run: sudo -n true");
  const long = askLine(ask("d", "handoff", `${"word ".repeat(40)}`, 1));
  assert.equal(long.length, 90);
  assert.ok(long.endsWith("…"));
});

test("the banner says the newest card with a count of the rest, and buzzes for a card that comes while it is open only", () => {
  const first = bannerOf([], null);
  assert.deepEqual([first.newest, first.line, first.more, first.buzz], [null, "", 0, false]);
  const there = bannerOf([ask("a", "question", "Which?", 1), ask("b", "handoff", "Solve it", 2)], null);
  assert.deepEqual([there.newest.id, there.line, there.more, there.buzz], ["b", "Solve it", 1, false]);
  assert.equal(bannerOf([ask("a", "question", "Which?", 1), ask("b", "handoff", "Solve it", 2)], new Set(["a", "b"])).buzz, false);
  assert.equal(bannerOf([ask("c", "handoff", "Pay", 3), ask("b", "handoff", "Solve it", 2)], new Set(["b"])).buzz, true);
  assert.equal(bannerOf([ask("c", "handoff", "Pay", 3)], new Set(["b", "c"])).buzz, false);
  // A card that comes while nothing waited buzzes; an older one that is newest once the newest is answered does not.
  assert.equal(bannerOf([ask("a", "question", "Which?", 1)], new Set()).buzz, true);
  assert.equal(bannerOf([ask("a", "question", "Which?", 1)], new Set(["a", "b"])).buzz, false);
});
