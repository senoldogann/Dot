// What the sidebar's bots and group chats say (item 2256), as the phone's home says it.

import assert from "node:assert/strict";
import test from "node:test";

import { botEntries, teamEntries } from "../../src/dotagent/server/static/js/sidebotwords.js";

const agents = [
  { record: { id: "dot", name: "Dot", role: "", look: null }, home: { latest_run_id: "run_d" } },
  { record: { id: "agt_scout", name: "Scout", role: "Finds jobs", look: { shape: "square" } }, home: null },
  { record: { id: "agt_tailor", name: "Tailor", role: "Writes CVs", look: null }, home: null },
];

const chat = (id, actor, status, at, extra) => ({
  id,
  actor_id: actor,
  team: null,
  latest_status: status,
  unread: false,
  updated_at: at,
  last_message: `${id} said`,
  title: id,
  ...extra,
});

test("each bot says whether it needs the owner, works, or its newest chat's last words", () => {
  const chats = [
    chat("thr_dot", null, "done", 30, { unread: true }),
    chat("thr_scout_old", "agt_scout", "done", 10, {}),
    chat("thr_scout", "agt_scout", "running", 20, {}),
    // A chat a team leads is the group chat's, not its lead's.
    chat("thr_team", "team_jobs", "running", 40, { team: { id: "team_jobs" } }),
  ];
  const [dot, scout, tailor] = botEntries(agents, chats, new Set(), "Dotty");
  assert.deepEqual([dot.name, dot.state, dot.line, dot.at, dot.unread], ["Dotty", "rest", "thr_dot said", 30, true]);
  assert.deepEqual([scout.state, scout.line, scout.at, scout.unread], ["working", "Working…", 20, false]);
  assert.deepEqual(scout.look, { shape: "square" });
  // A bot with no chat in the list says its role and no age.
  assert.deepEqual([tailor.state, tailor.line, tailor.at], ["rest", "Writes CVs", null]);
  const waiting = botEntries(agents, chats, new Set(["thr_scout_old"]), "Dotty")[1];
  assert.deepEqual([waiting.state, waiting.line], ["needs", "Needs you"]);
});

test("a group chat shows two of its bots' faces and what it is for, else who is in it", () => {
  const [jobs, plain] = teamEntries([
    {
      record: { id: "team_jobs", name: "Jobs", purpose: "Apply for jobs" },
      members: [
        { id: "agt_scout", name: "Scout", look: { shape: "square" } },
        { id: "agt_tailor", name: "Tailor" },
        { id: "agt_sender", name: "Sender" },
      ],
      latest: { updated_at: 50 },
    },
    { record: { id: "team_x", name: "X", purpose: "" }, members: [{ id: "agt_a", name: "A" }, { id: "agt_b", name: "B" }], latest: null },
  ]);
  assert.deepEqual(jobs, {
    id: "team_jobs",
    name: "Jobs",
    members: [
      { id: "agt_scout", look: { shape: "square" } },
      { id: "agt_tailor", look: null },
    ],
    line: "Apply for jobs",
    at: 50,
  });
  assert.deepEqual([plain.line, plain.at], ["A, B", null]);
});
