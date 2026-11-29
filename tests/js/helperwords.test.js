// The engine of a helper as every helper row says it (helperwords.js, owner 2026-11-28): the provider, the model and
// the reasoning level, each left out when there is none, as DotNext's `engineWords` says them.

import assert from "node:assert/strict";
import { test } from "node:test";

import { engineWords } from "../../src/dotagent/server/static/js/helperwords.js";

test("a helper's engine names its provider, its model and its level", () => {
  assert.equal(engineWords("opencode_go:deepseek-v4.1-flash", "high"), "OpenCode Go · deepseek-v4.1-flash · High");
});

test("a helper with no level and a model reference with no provider say only what they have", () => {
  assert.equal(engineWords("claude_code:opus", null), "Claude Code · opus");
  assert.equal(engineWords("scripted", null), "scripted");
});
