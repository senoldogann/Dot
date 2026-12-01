// The phone's themes are the web's (item 2282): ios/Next/Design/ThemePalettes.swift is what
// ios/Next/scripts/theme_palettes.mjs makes from the web's palettes now, and names every theme the web offers.

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { PALETTES } from "../../src/dotagent/server/static/js/appearance/palettes.js";
import { MORE_THEMES } from "../../src/dotagent/server/static/js/appearance/palettes-more.js";
import { THEME_IDS, swiftSource } from "../../ios/Next/scripts/theme_palettes.mjs";

test("the phone's theme palettes are made from the web's palettes as they are now", () => {
  const written = readFileSync(new URL("../../ios/Next/Design/ThemePalettes.swift", import.meta.url), "utf8");
  assert.equal(written, swiftSource(), "run `node ios/Next/scripts/theme_palettes.mjs` and commit what it writes");
});

// theme.js's THEMES (which needs a window): its two looks, the palettes of palettes.js, then those of palettes-more.js.
test("the phone offers every theme of the web, in its order", () => {
  assert.deepEqual(THEME_IDS, ["neutral", "paper", ...Object.keys(PALETTES), ...MORE_THEMES.map(([id]) => id)]);
});
