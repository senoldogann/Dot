import assert from "node:assert/strict";
import { test } from "node:test";

import { botProfileAbilities, botProfileStatus } from "../../src/dotagent/server/static/js/sidebotwords.js";

const chat = (latest_status, asks = 0, source = "") => ({ summary: { latest_status, source }, asks });

test("bot profile uses the connection, then owner asks, then chat work", () => {
  assert.equal(botProfileStatus(false, [chat("running"), chat("blocked")]), "offline");
  assert.equal(botProfileStatus(true, [chat("running"), chat("done", 1)]), "waiting");
  assert.equal(botProfileStatus(true, [chat("running"), chat("blocked")]), "waiting");
  assert.equal(botProfileStatus(true, [chat("queued")]), "working");
  assert.equal(botProfileStatus(true, [chat("running", 0, "schedule"), chat("done")]), "connected");
  assert.equal(botProfileStatus(true, []), "connected");
});

test("bot profile shows only connected apps and skills it can use", () => {
  const palette = {
    servers: [{ name: "work-board", tools: [{ name: "board_read" }] }, { name: "stale", tools: [] }],
    accounts: [{ provider_name: "Mail account" }],
    skills: [{ name: "Write a memo" }],
  };
  assert.deepEqual(botProfileAbilities(["board_read"], palette), { apps: ["Work Board"], skills: [] });
  assert.deepEqual(botProfileAbilities(["mail_read", "skill"], palette), { apps: ["Mail account"], skills: ["Write a memo"] });
  assert.deepEqual(botProfileAbilities([], palette), { apps: ["Work Board", "Mail account"], skills: ["Write a memo"] });
});
