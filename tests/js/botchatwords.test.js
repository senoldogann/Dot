// What the Chats sheet over a phone's composer lists (botchatwords.js, item 2722): the chats of the bot the open chat is
// with, in the order the phone's sheet has them. Pure, so it runs under Node.

import assert from "node:assert/strict";
import { test } from "node:test";

import { botChatRows, chatStand, otherChatsAttention, standWords } from "../../src/dotagent/server/static/js/botchatwords.js";

/** A row of `GET /threads/view`; each test changes what it is about. */
function row(id, changes = {}, asks = 0) {
  return {
    asks,
    summary: {
      id,
      latest_run_id: `run-${id}`,
      title: `Chat ${id}`,
      source: "web",
      latest_status: "done",
      unread: false,
      updated_at: 1,
      hidden_at: null,
      actor_id: null,
      team: null,
      ...changes,
    },
  };
}

test("a chat stands as it waits on the owner, works, is unread or rests", () => {
  assert.equal(chatStand(row("a", {}, 1)), "needs");
  assert.equal(chatStand(row("a", { latest_status: "blocked" })), "needs");
  for (const status of ["queued", "running", "ending"]) {
    assert.equal(chatStand(row("a", { latest_status: status })), "working");
  }
  assert.equal(chatStand(row("a", { unread: true })), "unread");
  assert.equal(chatStand(row("a")), "rest");
  // Work that is still going beats the unread mark.
  assert.equal(chatStand(row("a", { latest_status: "running", unread: true })), "working");
});

test("the sheet lists every chat of the bot: waits and works first, then unread, then the rest by latest move", () => {
  const rows = [
    row("old", { updated_at: 1 }),
    row("open", { updated_at: 2 }),
    row("unread", { updated_at: 3, unread: true }),
    row("work", { updated_at: 4, latest_status: "running" }),
    row("ask", { updated_at: 5 }, 1),
    row("newer", { updated_at: 6 }),
  ];
  const listed = botChatRows(rows, "open");
  assert.deepEqual(
    listed.map((chat) => chat.id),
    ["ask", "work", "unread", "newer", "open", "old"],
  );
  assert.deepEqual(
    listed.map((chat) => chat.stand),
    ["needs", "working", "unread", "rest", "rest", "rest"],
  );
  assert.deepEqual(
    listed.filter((chat) => chat.current).map((chat) => chat.id),
    ["open"],
  );
  assert.equal(listed[0].runId, "run-ask");
});

test("another bot's chats, a bot's own work and hidden chats are left out, the open chat never", () => {
  const rows = [
    row("open", { actor_id: "agt_a", source: "schedule" }),
    row("same", { actor_id: "agt_a" }),
    row("other", { actor_id: "agt_b" }),
    row("dots", { actor_id: null }),
    row("review", { actor_id: "agt_a", source: "review" }),
    row("hidden", { actor_id: "agt_a", hidden_at: 9 }),
  ];
  assert.deepEqual(
    botChatRows(rows, "open").map((chat) => chat.id),
    // Same last move: the later id first.
    ["same", "open"],
  );
  // Dot's chats are those with no actor; a team's are its own.
  assert.deepEqual(
    botChatRows([row("d1"), row("d2", { updated_at: 2 }), row("x", { actor_id: "agt_b" })], "d1").map((chat) => chat.id),
    ["d2", "d1"],
  );
  const team = { id: "team_1" };
  const led = [row("t1", { actor_id: "team_1", team }), row("t2", { actor_id: "team_1", team, updated_at: 2 }), row("lead", { actor_id: "team_1", team: null })];
  assert.deepEqual(
    botChatRows(led, "t1").map((chat) => chat.id),
    ["t2", "t1"],
    "a chat a team leads goes with the team's chats, not its lead's",
  );
  assert.deepEqual(botChatRows(rows, "gone"), [], "a chat that is not listed has no sheet");
});

test("the button counts the other chats that work, wait for the owner or are unread", () => {
  const rows = [row("open", { latest_status: "running" }), row("work", { latest_status: "running" }), row("unread", { unread: true }), row("rest")];
  assert.equal(otherChatsAttention(botChatRows(rows, "open")), 2);
  assert.equal(otherChatsAttention(botChatRows([row("open"), row("rest")], "open")), 0);
});

test("a chat at rest says nothing of how it stands; the others do, in the tasks' words", () => {
  assert.equal(standWords("rest"), null);
  assert.equal(standWords("working"), "Working");
  assert.equal(standWords("needs"), "Waits for you");
  assert.equal(standWords("unread"), "Unread");
});
