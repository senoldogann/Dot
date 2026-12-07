// Why a bot is overloaded, as its page says it (item 2067).
import assert from "node:assert/strict";
import { test } from "node:test";

import { overloadLines } from "../../src/dotagent/server/static/js/botwork.js";

test("an overloaded bot's reasons become catalogue lines; none, an old daemon's and an unknown reason say nothing", () => {
  const load = {
    reasons: [
      { kind: "orders", count: 7, limit: 5 },
      { kind: "later", count: 1, limit: 0 },
      { kind: "done_share", count: 60, limit: 90 },
    ],
  };
  assert.deepEqual(overloadLines(load), [
    { key: "views.agents.overloadOrders", values: { count: 7, limit: 5 } },
    { key: "views.agents.overloadDoneShare", values: { count: 60, limit: 90 } },
  ]);
  assert.deepEqual(overloadLines({ reasons: [] }), []);
  assert.deepEqual(overloadLines(null), []);
  assert.deepEqual(overloadLines(undefined), []);
});
