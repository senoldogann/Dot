import assert from "node:assert/strict";
import { test } from "node:test";

import { appIconFile, appIconOf, tabIconSvg } from "../../src/dotagent/server/static/js/appicon.js";

test("a saved app icon is kept, and none or an unknown one is the minimal default", () => {
  assert.equal(appIconOf("plush"), "plush");
  assert.equal(appIconOf(null), "minimal");
  assert.equal(appIconOf("sparkly"), "minimal");
});

test("each app icon's files are in its own folder", () => {
  assert.equal(appIconFile("minimal", "touch-icon-180.png"), "/icons/touch-icon-180.png");
  assert.equal(appIconFile("plush", "icon-192.png"), "/icons/plush/icon-192.png");
});

test("the tab's icon names its state and wears a spot only while Dot works or waits", () => {
  const picture = "data:image/png;base64,AAAA";
  for (const state of ["idle", "working", "waiting"]) {
    const svg = tabIconSvg(picture, state);
    assert.match(svg, new RegExp(`data-state="${state}"`));
    assert.match(svg, /<image href="data:image\/png;base64,AAAA"/);
    assert.equal(svg.includes("<circle"), state !== "idle");
  }
});
