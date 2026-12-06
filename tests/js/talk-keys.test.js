// The line that sends the owner to their Google AI Studio key names the Settings tab the key is on (item 2735, issue
// #1869): the AI services page, under the label each catalogue gives that tab, never a page that does not exist.

import assert from "node:assert/strict";
import test from "node:test";

import { EN } from "../../src/dotagent/server/static/js/lang/en.js";
import { TR } from "../../src/dotagent/server/static/js/lang/tr.js";

test("the Talk key's line names the AI services tab in both languages", () => {
  assert.ok(
    EN["talk.missingKey"].includes(`Settings › ${EN["settingstabs.aiServices"]}`),
    `the English line does not name Settings › ${EN["settingstabs.aiServices"]}: ${EN["talk.missingKey"]}`,
  );
  assert.ok(
    TR["talk.missingKey"].includes(`Ayarlar › ${TR["settingstabs.aiServices"]}`),
    `the Turkish line does not name Ayarlar › ${TR["settingstabs.aiServices"]}: ${TR["talk.missingKey"]}`,
  );
  assert.doesNotMatch(EN["talk.missingKey"], /Providers/);
  assert.doesNotMatch(TR["talk.missingKey"], /Sağlayıcılar/);
});
