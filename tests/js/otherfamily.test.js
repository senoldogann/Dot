// The model the automatic other-family check asks for runs on the main model (providers.js, item 2114), as
// llm/roles.py picks it.

import assert from "node:assert/strict";
import { test } from "node:test";

import { otherFamilyPick } from "../../src/dotagent/server/static/js/providers.js";

const FAMILIES = {
  "opencode_go:deepseek-v4.1-flash": "deepseek",
  "claude_code:opus": "claude",
  "google:gemini-3.8-flash": "gemini",
  "opencode:kimi-free": "kimi",
};
const familyOf = (ref) => FAMILIES[ref] ?? null;

test("the review model, the fallbacks then the task models, the first of another family that answers reviews", () => {
  const models = { main: "claude_code:opus", review: "claude_code:opus", standby: ["opencode:kimi-free", "google:gemini-3.8-flash"], kinds: {} };
  assert.deepEqual(otherFamilyPick(models, familyOf), { family: "claude", pick: "google:gemini-3.8-flash" });
  assert.deepEqual(otherFamilyPick({ ...models, main: "opencode_go:deepseek-v4.1-flash" }, familyOf), { family: "deepseek", pick: "claude_code:opus" });
  assert.deepEqual(otherFamilyPick({ ...models, standby: [], kinds: { code: "google:gemini-3.8-flash" } }, familyOf).pick, "google:gemini-3.8-flash");
});

test("no model of another family, or a main model of no known family, picks none", () => {
  assert.deepEqual(otherFamilyPick({ main: "claude_code:opus", review: "claude_code:opus", standby: ["opencode:kimi-free"] }, familyOf), { family: "claude", pick: "" });
  assert.deepEqual(otherFamilyPick({ main: "ollama:local", review: "claude_code:opus", standby: [] }, familyOf), { family: null, pick: "" });
});
