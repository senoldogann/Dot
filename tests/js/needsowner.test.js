// One rule for what needs the owner and what counts as unread (item 2843): the cases are in
// tests/fixtures/needs_owner.json, which DotEngine's NeedsOwnerTests reads too, so that the web and the phone cannot drift
// apart on it.

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import {
  askedChats,
  botEntries,
  needsOwner,
  needsOwnerChats,
  ordinaryUnreadChats,
  teamEntries,
} from "../../src/dotagent/server/static/js/sidebotwords.js";

const FIXTURE = JSON.parse(readFileSync(new URL("./../fixtures/needs_owner.json", import.meta.url), "utf8"));

/** A chat of the fixture as the web's list holds it: the fixture's `asks` are the waiting rows the page reads. */
function listed(chat, actor) {
  return { ...chat, title: chat.id, latest_run_id: `run-${chat.id}`, actor_id: actor, team: null, last_message: "Done" };
}

for (const one of FIXTURE.cases) {
  test(one.name, () => {
    const owners = [
      ...Object.entries(one.bots).map(([id, chats]) => ({ id, group: false, chats: chats.map((chat) => listed(chat, null)) })),
      ...Object.entries(one.groups).map(([id, chats]) => ({ id, group: true, chats: chats.map((chat) => listed(chat, id)) })),
    ];
    const chats = owners.flatMap((owner) => owner.chats);
    // The page learns of an ask from the waiting rows: one for each chat the fixture says an ask waits in.
    const rows = chats.filter((chat) => chat.asks > 0).map((chat) => ({ run_id: chat.latest_run_id, thread_id: chat.id }));
    const asked = askedChats(rows, chats);
    assert.deepEqual(needsOwnerChats(owners, asked, one.except), one.expect.needsOwner);
    assert.deepEqual(ordinaryUnreadChats(owners, new Set(one.muted), one.except), one.expect.ordinaryUnread);
    // The rows of the bots and the groups: what the sidebar draws says the same.
    const bots = botEntries(
      owners.filter((owner) => !owner.group).map((owner) => ({ record: { id: owner.id, name: owner.id, role: "" }, home: null })),
      chats.filter((chat) => chat.actor_id === null),
      asked,
      "Dot",
    );
    const groups = teamEntries(
      owners.filter((owner) => owner.group).map((owner) => ({ record: { id: owner.id, name: owner.id }, members: [], latest: null, home: null })),
      chats.map((chat) => ({ ...chat, team: { id: chat.actor_id } })),
      asked,
    );
    for (const [id, badge] of Object.entries(one.expect.badges)) {
      const entry = [...bots, ...groups].find((each) => each.id === id);
      assert.ok(entry !== undefined, `no row for ${id}`);
      assert.equal(entry.unread, badge.unread > 0, `${id}'s unread mark`);
      assert.equal(entry.state === "needs", badge.needs, `${id} needs you`);
    }
  });
}

test("a chat whose newest run is not the one that waits is still asked in, as a helper's or a task's chat is", () => {
  const chats = [
    { id: "chat", latest_run_id: "run-new", latest_status: "done" },
    { id: "other", latest_run_id: "run-other", latest_status: "done" },
  ];
  // An older run of the chat waits (its `thread_id`), and a helper whose delegations start in `other`.
  const asked = askedChats(
    [
      { run_id: "run-old", thread_id: "chat" },
      { run_id: "run-helper", thread_id: "helper-thread", root_thread_id: "other" },
      { run_id: "run-nobody", thread_id: "unlisted" },
    ],
    chats,
  );
  assert.deepEqual([...asked].sort(), ["chat", "other"]);
  assert.equal(needsOwner(chats[0], asked), true);
  assert.equal(needsOwner({ id: "third", latest_status: "blocked" }, asked), true, "a blocked run needs the owner before its ask is read");
  assert.equal(needsOwner({ id: "third", latest_status: "done" }, asked), false);
});
