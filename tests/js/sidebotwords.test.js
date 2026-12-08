// What the sidebar's bots and group chats say (item 2256), as the phone's home says it.

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { agentsReadOnLive, botChats, botEntries, botOfMainChat, openOwnerKey, orderedChatEntries, ownersKey, teamChats, teamEntries } from "../../src/dotagent/server/static/js/sidebotwords.js";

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
  assert.deepEqual([dot.name, dot.state, dot.orderAt, dot.unread], ["Dotty", "rest", 30, true]);
  assert.deepEqual([scout.state, scout.orderAt, scout.unread], ["working", 20, false]);
  assert.deepEqual(scout.look, { shape: "square" });
  // A bot with no chat in the list rests, and stands where it was made.
  assert.equal(tailor.state, "rest");
  // A row shows its name and its face alone (the owner's ask of 2026-12-08): it has no line of last words and no age.
  assert.deepEqual(Object.keys(dot).sort(), ["hidden", "home", "id", "look", "name", "orderAt", "state", "unread"]);
  const waiting = botEntries(agents, chats, new Set(["thr_scout_old"]), "Dotty")[1];
  assert.equal(waiting.state, "needs");
});

test("a bot the owner hid says so, and Dot is never hidden (item 2465)", () => {
  const hid = agents.map(({ record, home }) => ({ record: { ...record, hidden_at: 1_700_000_000 }, home }));
  assert.deepEqual(
    botEntries(hid, [], new Set(), "Dotty").map((entry) => entry.hidden),
    [false, true, true],
  );
  assert.deepEqual(
    botEntries(agents, [], new Set(), "Dotty").map((entry) => entry.hidden),
    [false, false, false],
  );
});

test("a bot that exists only inside its team has no row until something of it waits for the owner (item 2892)", () => {
  const members = [
    agents[0],
    { ...agents[1], team_only: true },
    { ...agents[2], team_only: false },
  ];
  assert.deepEqual(
    botEntries(members, [], new Set(), "Dotty").map((entry) => entry.id),
    ["dot", "agt_tailor"],
  );
  // One of its chats waits for the owner (a schedule's, say): it shows, as a hidden bot's does.
  const asking = [chat("thr_scout_ask", "agt_scout", "blocked", 20, { source: "schedule" })];
  assert.deepEqual(
    botEntries(members, asking, new Set(["thr_scout_ask"]), "Dotty").map((entry) => entry.id),
    ["dot", "agt_scout", "agt_tailor"],
  );
});

test("a group chat shows two of its bots' faces and what it is for, else who is in it", () => {
  const [jobs, plain] = teamEntries(
    [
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
    ],
    [],
    new Set(),
  );
  assert.deepEqual(jobs, {
    id: "team_jobs",
    name: "Jobs",
    members: [
      { id: "agt_scout", look: { shape: "square" } },
      { id: "agt_tailor", look: null },
    ],
    state: "rest",
    orderAt: 50,
    unread: false,
    hidden: false,
  });
  assert.equal(plain.state, "rest");
});

test("a group chat the owner hid says so, and one with no flag is in sight (item 2880)", () => {
  const [hidden, shown, old] = teamEntries(
    [
      { record: { id: "team_a", name: "A", hidden_at: 1_700_000_000 }, members: [] },
      { record: { id: "team_b", name: "B", hidden_at: null }, members: [] },
      { record: { id: "team_c", name: "C" }, members: [] },
    ],
    [],
    new Set(),
  );
  assert.deepEqual([hidden.hidden, shown.hidden, old.hidden], [true, false, false]);
});

test("a group chat says where the chats it leads stand, as a bot does", () => {
  const teams = [
    { record: { id: "team_jobs", name: "Jobs", purpose: "Apply for jobs" }, members: [{ id: "agt_scout", name: "Scout" }], latest: { updated_at: 5 } },
    { record: { id: "team_x", name: "X", purpose: "Other work" }, members: [], latest: null },
  ];
  const led = (id, team, status, at, extra) => chat(id, team, status, at, { team: { id: team }, ...extra });
  const chats = [
    led("thr_old", "team_jobs", "done", 10, { unread: true }),
    led("thr_now", "team_jobs", "running", 40, {}),
    // A bot's own chat inside a team's is not the group chat's, and Dot's chats are never one's.
    chat("thr_part", "agt_scout", "running", 60, { team: { id: "team_x" } }),
    chat("thr_dot", null, "blocked", 70, {}),
  ];
  const [jobs, other] = teamEntries(teams, chats, new Set());
  assert.deepEqual([jobs.state, jobs.unread], ["working", true]);
  assert.deepEqual([other.state, other.unread], ["rest", false]);
  const asked = teamEntries(teams, chats, new Set(["thr_old"]))[0];
  assert.equal(asked.state, "needs");
  // At rest it is where its newest chat is.
  const rested = teamEntries(teams, [led("thr_done", "team_jobs", "done", 80, {})], new Set())[0];
  assert.deepEqual([rested.state, rested.orderAt], ["rest", 80]);
});

test("a row's Mark read reads its own chats: Dot's are those of no agent, and a team's those it leads (item 2326)", () => {
  const chats = [
    chat("thr_dot", null, "done", 30, {}),
    chat("thr_scout", "agt_scout", "done", 10, {}),
    chat("thr_scout_new", "agt_scout", "done", 20, {}),
    chat("thr_team", "team_jobs", "done", 40, { team: { id: "team_jobs" } }),
  ];
  assert.deepEqual(botChats("dot", chats).map(({ id }) => id), ["thr_dot"]);
  assert.deepEqual(botChats("agt_scout", chats).map(({ id }) => id), ["thr_scout_new", "thr_scout"]);
  assert.deepEqual(teamChats("team_jobs", chats).map(({ id }) => id), ["thr_team"]);
  assert.deepEqual(botChats("team_jobs", chats), [], "a chat a team leads is no bot's");
});

// The lifecycle stream replays nothing, so the sidebar reads the agents when it goes live, except the first time when the
// read as Dot opened already gave them (item 2679, #1817). A read that failed gives none: the section stays hidden
// until a later read unless that first live reads them (item 2708, #1863).
test("a healthy open reads the agents once, a first live after a failed read reads them again", () => {
  assert.equal(agentsReadOnLive({ first: true, opened: true }), false, "deduplicated: the open's read stands");
  assert.equal(agentsReadOnLive({ first: true, opened: false }), true, "the open's read failed, nothing is drawn");
});

test("every live after the first reads the agents, whatever the last read gave", () => {
  assert.equal(agentsReadOnLive({ first: false, opened: true }), true);
  assert.equal(agentsReadOnLive({ first: false, opened: false }), true);
});

// The same ids, states, pin order, and expected order as BotsTests.testOneChatOrder.
test("one list puts Dot first, then pins across kinds, attention, and recent activity", () => {
  const fixtures = [
    ["pin-bot", "bot", "done", 2],
    ["unread-bot", "bot", "done", 45],
    ["waiting-bot", "bot", "done", 25],
    ["rest-bot", "bot", "done", 90],
    ["tie-z", "bot", "done", 10],
    ["pin-group", "group", "done", 1],
    ["work-group", "group", "running", 35],
    ["rest-group", "group", "done", 80],
    ["tie-a", "group", "done", 10],
  ];
  // An idle bot and a newer group, neither with a chat: each stands where it was made.
  const bots = [{ record: { id: "dot", name: "Dot", role: "" } }, ...fixtures.filter(([, kind]) => kind === "bot").map(([id]) => ({ record: { id, name: id, role: "" } })),
    { record: { id: "idle-bot", name: "idle-bot", role: "", created_at: 55 } }];
  const groups = [...fixtures.filter(([, kind]) => kind === "group").map(([id]) => ({ record: { id, name: id } })),
    { record: { id: "new-group", name: "new-group", created_at: 60 } }];
  const chats = fixtures.map(([id, kind, status, at]) => chat(`chat-${id}`, id, status, at, {
    unread: id === "unread-bot", team: kind === "group" ? { id } : null,
  }));
  const waiting = new Set(["chat-waiting-bot"]);
  assert.deepEqual(
    orderedChatEntries(botEntries(bots, chats, waiting, "Dot"), teamEntries(groups, chats, waiting), ["pin-group", "pin-bot"]).map(({ row }) => row.id),
    ["dot", "pin-group", "pin-bot", "unread-bot", "work-group", "waiting-bot", "rest-bot", "rest-group", "new-group", "idle-bot",
      "tie-a", "tie-z"],
  );
});

test("a main chat outside the list contributes activity without overriding the live row", () => {
  const home = chat("home", "agt_scout", "blocked", 40, { unread: true });
  const [outside] = botEntries([{ record: agents[1].record, home }], [], new Set(), "Dot");
  assert.deepEqual([outside.state, outside.orderAt, outside.unread], ["needs", 40, true]);
  const [live] = botEntries([{ record: agents[1].record, home }], [{ ...home, latest_status: "done", unread: false }], new Set(), "Dot");
  assert.deepEqual([live.state, live.unread], ["rest", false]);
});

test("the owners' key is made from the projection a paint holds, never by building it again (item 2842)", () => {
  const chats = [chat("thr_scout", "agt_scout", "running", 20, {}), chat("thr_dot", null, "done", 30, {})];
  const bots = botEntries(agents, chats, new Set(), "Dot");
  const groups = teamEntries([], chats, new Set());
  const key = ownersKey({ bots, groups }, ["agt_scout"]);
  // The same projection and pins give the same key, and the key follows what it is given: a bot's home run, the pins.
  assert.equal(ownersKey({ bots, groups }, ["agt_scout"]), key);
  assert.notEqual(ownersKey({ bots, groups }, []), key);
  const moved = bots.map((bot) => (bot.id === "dot" ? { ...bot, home: { latest_run_id: "run_other" } } : bot));
  assert.notEqual(ownersKey({ bots: moved, groups }, ["agt_scout"]), key);
  // A projection of nothing is a key of nothing, and the entries are only read: what was passed is as it was.
  assert.equal(ownersKey({ bots: [], groups: [] }, []), "[[],[],[]]");
  assert.deepEqual(bots, botEntries(agents, chats, new Set(), "Dot"));
});

test("the sidebar builds the owners' projection once a paint and keys from it (item 2842)", () => {
  const source = readFileSync(new URL("../../src/dotagent/server/static/js/sidebar.js", import.meta.url), "utf8");
  const paint = source.slice(source.indexOf("  function paintChats() {"));
  const body = paint.slice(0, paint.indexOf("\n  }\n"));
  // One build in the paint, and the key takes it with the pins already in hand; the key builds nothing of its own.
  assert.equal(body.match(/ownerEntries\(\)/g)?.length, 1);
  assert.match(body, /ownersShown = ownersKey\(owners, pins\);/);
  assert.doesNotMatch(source, /function ownersKey\b/);
  assert.doesNotMatch(source, /ownersKey\(\)/);
});

test("an open chat marks no owner's row, a group chat's own page marks its row (item 2879)", () => {
  // A chat of a bot, of Dot, or of a group stands in the list by its own row; the owner's row is not marked with it.
  assert.equal(openOwnerKey("runs", "#/runs/run_1"), null);
  assert.equal(openOwnerKey("agents", "#/agents/agt_scout"), null);
  assert.equal(openOwnerKey("teams", "#/teams/team_ops"), "group:team_ops");
  assert.equal(openOwnerKey("teams", "#/teams/team_ops/edit"), "group:team_ops");
  assert.equal(openOwnerKey("teams", "#/teams"), null);
});

test("a bot's own main chat, with no title of its own, has no row beside the bot's (item 2921)", () => {
  const bots = botEntries(agents, [], new Set(), "General Use");
  const main = new Map([
    ["dot", "thr_dot"],
    ["agt_scout", "thr_scout"],
  ]);
  const of = (id, title) => botOfMainChat({ id, title }, bots, main)?.id ?? null;
  // No title, or the bot's name (as the list compares it), is the bot's own chat.
  assert.equal(of("thr_dot", ""), "dot");
  assert.equal(of("thr_dot", "  general use "), "dot");
  assert.equal(of("thr_scout", "SCOUT"), "agt_scout");
  // A title of its own, another chat of the bot and a chat that is no bot's keep their rows.
  assert.equal(of("thr_dot", "Ship the dictation work"), null);
  assert.equal(of("thr_scout_old", ""), null);
  assert.equal(of("thr_elsewhere", ""), null);
  // A bot with no main chat answers for none.
  assert.equal(of("thr_tailor", ""), null);
});
