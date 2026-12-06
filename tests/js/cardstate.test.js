import assert from "node:assert/strict";
import { test } from "node:test";

import { AGENT_DECIDER, CHAT_DECIDER, REPLACED_DECIDER, cardState } from "../../src/dotagent/server/static/js/cardstate.js";

test("a card that waits is open, whether its run waits on it or went on", () => {
  assert.equal(cardState("pending", null), "open");
  assert.equal(cardState("left", null), "open");
});

test("a tap, an answer on the card and a message in the chat all answer it", () => {
  assert.equal(cardState("approved", "ui"), "answered");
  assert.equal(cardState("approved", CHAT_DECIDER), "answered");
  assert.equal(cardState("denied", "ui"), "skipped");
});

test("an expired card says whether it was asked again, closed by its run, or only ran out", () => {
  assert.equal(cardState("expired", REPLACED_DECIDER), "replaced");
  assert.equal(cardState("expired", AGENT_DECIDER), "closed");
  assert.equal(cardState("expired", "system"), "expired");
  // An event stored before item 2683 carries no decider.
  assert.equal(cardState("expired", null), "expired");
});

test("a status no card has is refused, not drawn as one it is not", () => {
  assert.throws(() => cardState("maybe", null), /no status "maybe"/);
});
