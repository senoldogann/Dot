import assert from "node:assert/strict";
import { test } from "node:test";

import { starterCards } from "../../src/dotagent/server/static/js/chatstarters.js";

const plain = ["week", "draft", "ideas", "explain"];

test("a bot's eligible starters stay first; unknown daemon cards are ignored", () => {
  assert.deepEqual(starterCards(["cartoon", "new", "cartoon"], false), ["cartoon", ...plain]);
  assert.deepEqual(starterCards(undefined, false), plain);
});

test("restricted modes show only conversation drafts", () => {
  assert.deepEqual(starterCards(["mail", "downloads", ...plain], true), plain);
});
