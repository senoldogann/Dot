// What a chat's row says it waits on (item 2010, DotNext's item 1920).
import assert from "node:assert/strict";
import test from "node:test";

import { chatRowKey, sameChatRow, waitsOn } from "../../src/dotagent/server/static/js/rowwaits.js";

test("a run at work that waits on its helpers says how many, live", () => {
  assert.deepEqual(waitsOn({ latest_status: "running", helpers: 2, background: [] }), { words: "Waiting for 2 helpers…", live: true });
  assert.deepEqual(waitsOn({ latest_status: "running", helpers: 1, background: [] }), { words: "Waiting for 1 helper…", live: true });
});

test("a run at work that waits on none says nothing of its own, whatever works in the background", () => {
  assert.equal(waitsOn({ latest_status: "running", helpers: 0, background: [{ title: "npm run dev" }] }), null);
});

test("a chat at rest with something working for it says the first of it, quietly, cut for its row's name", () => {
  assert.deepEqual(waitsOn({ latest_status: "done", helpers: 0, background: [{ title: "npm run dev" }, { title: "Every 10 min" }] }), {
    words: "Waiting · npm run dev",
    live: false,
  });
  const long = waitsOn({ latest_status: "done", helpers: 0, background: [{ title: "x".repeat(200) }] });
  assert.equal(long?.words.length, "Waiting · ".length + 80);
});

test("a chat at rest with nothing working for it, or a daemon from before, says nothing", () => {
  assert.equal(waitsOn({ latest_status: "done", helpers: 0, background: [] }), null);
  assert.equal(waitsOn({ latest_status: "failed" }), null);
});

test("the row key ignores message and helper details it never shows", () => {
  const agent = { id: "dot", name: "Dot" };
  const chat = { title: "Work", latest_run_id: "r", latest_status: "done", updated_at: 5, unread_tasks: ["a"] };
  const before = chatRowKey({ ...chat, last_message: "old" }, agent, 1, null, null);
  const after = chatRowKey({ last_message: "new", ...chat }, agent, 1, null, null);
  assert.equal(sameChatRow(before, after), true);
  assert.equal(sameChatRow(before, chatRowKey({ ...chat, unread_tasks: ["b"] }, agent, 1, null, null)), false);
  assert.equal(sameChatRow(before, chatRowKey(chat, { ...agent, id: "other" }, 1, null, null)), false);
  assert.equal(sameChatRow(before, chatRowKey({ ...chat, hidden_at: 20 }, agent, 1, null, null)), false);
  assert.equal(sameChatRow(before, chatRowKey({ ...chat, main_of: "bot" }, agent, 1, null, null)), false);
});

test("changes to what waits, the first background name, and the number of helpers refresh the row", () => {
  const chat = { title: "Work", latest_run_id: "r", latest_status: "done", updated_at: 5 };
  const agent = { id: "dot", name: "Dot" };
  const question = { title: "Which date?", detail: "The next run" };
  const other = { title: "Which folder?", detail: "The next run" };
  const dock = { helpers: 0, background: [{ title: "Backup" }] };
  const before = chatRowKey(chat, agent, 1, [question], dock);
  assert.equal(sameChatRow(before, chatRowKey(chat, agent, 1, [{ ...question, id: "elsewhere" }], dock)), true);
  assert.equal(sameChatRow(before, chatRowKey(chat, agent, 2, [question], dock)), false);
  assert.equal(sameChatRow(before, chatRowKey(chat, agent, 1, [other], dock)), false);
  assert.equal(sameChatRow(before, chatRowKey(chat, agent, 1, [question], { ...dock, background: [{ title: "Export" }] })), false);
  assert.equal(sameChatRow(chatRowKey(chat, agent, 0, [], null), chatRowKey(chat, agent, 0, null, null)), false);
});
