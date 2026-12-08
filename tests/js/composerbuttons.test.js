// The composer's one button (composerbuttons.js, item 2664), held equal to the phone's `composerButtons` and to its
// words in both languages. A message sent while a run works is a steer (item 2772): the button has no other way, and it is never a Stop (item 2950).

import assert from "node:assert/strict";
import test from "node:test";

import { composerActionGlyph, composerActionWords, composerButtons } from "../../src/dotagent/server/static/js/composerbuttons.js";
import { TR } from "../../src/dotagent/server/static/js/lang/tr.js";

test("the button is Send and stays Send while a run works (the Stop is the status line's), or Queue for a run that takes no steer", () => {
  const now = (hasContent, runActive, followUp, editing = false) => ({ hasContent, runActive, followUp, editing });
  assert.deepEqual(composerButtons(now(false, false, "steer")), { primary: "send", enabled: false });
  assert.deepEqual(composerButtons(now(true, false, "steer")), { primary: "send", enabled: true });
  // A run at work: the button is never a Stop, with the box empty or not; words in it steer the run.
  assert.deepEqual(composerButtons(now(false, true, "steer")), { primary: "send", enabled: false });
  assert.deepEqual(composerButtons(now(true, true, "steer")), { primary: "send", enabled: true });
  // A run a Terminal command drives takes no steer: the words wait in the chat's queue.
  assert.deepEqual(composerButtons(now(true, true, "queue")), { primary: "queue", enabled: true });
  assert.deepEqual(composerButtons(now(false, true, "queue")), { primary: "queue", enabled: false });
  for (const runActive of [false, true]) {
    for (const followUp of ["queue", "steer"]) {
      for (const hasContent of [false, true]) {
        assert.notEqual(composerButtons(now(hasContent, runActive, followUp)).primary, "stop");
      }
    }
  }
  // An edit of a queued message is confirmed, and nothing else is offered: the save goes when the words are there.
  assert.deepEqual(composerButtons(now(true, true, "steer", true)), { primary: "confirmEdit", enabled: true });
  assert.equal(composerButtons(now(false, false, "steer", true)).enabled, false);
});

test("each action wears the phone's glyph: the arrow, the queue's triangle, the turn into the run, the square, the tick", () => {
  assert.equal(composerActionGlyph("send"), "arrowUp");
  assert.equal(composerActionGlyph("queue"), "queue");
  assert.equal(composerActionGlyph("steer"), "steer");
  assert.equal(composerActionGlyph("stop"), "stop");
  assert.equal(composerActionGlyph("confirmEdit"), "check");
});

test("the button says Dot Next's words in both languages, and the choice between the ways is gone", () => {
  // `composerActionWords` in ios/Next/App/Words.swift.
  assert.equal(composerActionWords("send"), "Send");
  assert.equal(composerActionWords("queue"), "Queue: starts after this task");
  assert.equal(composerActionWords("steer"), "Send now into the running task");
  assert.equal(composerActionWords("stop"), "Stop");
  assert.equal(composerActionWords("confirmEdit"), "Save the queued message");
  // The Turkish of Localizable.xcstrings, which i18n.js reads once the interface is Turkish.
  assert.equal(TR["composer.queue"], "Sıraya al: bu görevden sonra başlar");
  assert.equal(TR["composer.steer"], "Çalışan göreve şimdi gönder");
  assert.equal(TR["composer.saveQueued"], "Sıradaki mesajı kaydet");
  // The send's menu and the setting that made the choice have no words left.
  for (const key of ["composer.sendWays", "composer.steerNow", "composer.queueFollowUp", "settings.busy", "intent.queueInstead"]) {
    assert.equal(key in TR, false, key);
  }
});
