// The composer's one button and its two ways (composerbuttons.js, item 2664), held equal to the phone's
// `composerButtons` and to its words in both languages.

import assert from "node:assert/strict";
import test from "node:test";

import {
  composerActionGlyph,
  composerActionWords,
  composerButtons,
  followUpDetail,
  followUpTitle,
} from "../../src/dotagent/server/static/js/composerbuttons.js";
import { TR } from "../../src/dotagent/server/static/js/lang/tr.js";

test("the button is Send, else Stop over an empty box, else the way a follow-up goes", () => {
  // `composerButtons(hasContent:runActive:followUp:editing:)` in ChatRules.swift.
  assert.deepEqual(composerButtons({ hasContent: false, runActive: false, followUp: "queue", editing: false }), {
    primary: "send",
    alternate: null,
    enabled: false,
  });
  assert.deepEqual(composerButtons({ hasContent: true, runActive: false, followUp: "queue", editing: false }), {
    primary: "send",
    alternate: null,
    enabled: true,
  });
  // A run at work and an empty box: the round button is its Stop, whatever the follow-up setting says.
  for (const followUp of ["queue", "steer"]) {
    assert.deepEqual(composerButtons({ hasContent: false, runActive: true, followUp, editing: false }), {
      primary: "stop",
      alternate: null,
      enabled: true,
    });
  }
  // The words go the setting's way, the other way beside it.
  assert.deepEqual(composerButtons({ hasContent: true, runActive: true, followUp: "queue", editing: false }), {
    primary: "queue",
    alternate: "steer",
    enabled: true,
  });
  assert.deepEqual(composerButtons({ hasContent: true, runActive: true, followUp: "steer", editing: false }), {
    primary: "steer",
    alternate: "queue",
    enabled: true,
  });
  // An edit of a queued message is confirmed, and nothing else is offered: the save goes when the words are there.
  assert.deepEqual(composerButtons({ hasContent: true, runActive: true, followUp: "queue", editing: true }), {
    primary: "confirmEdit",
    alternate: null,
    enabled: true,
  });
  assert.equal(composerButtons({ hasContent: false, runActive: false, followUp: "queue", editing: true }).enabled, false);
});

test("each action wears the phone's glyph: the arrow, the queue's triangle, the turn into the run, the square, the tick", () => {
  assert.equal(composerActionGlyph("send"), "arrowUp");
  assert.equal(composerActionGlyph("queue"), "queue");
  assert.equal(composerActionGlyph("steer"), "steer");
  assert.equal(composerActionGlyph("stop"), "stop");
  assert.equal(composerActionGlyph("confirmEdit"), "check");
});

test("the button and the menu say Dot Next's words in both languages", () => {
  // `composerActionWords`, `followUpTitle` and `followUpDetail` in ios/Next/App/Words.swift.
  assert.equal(composerActionWords("send"), "Send");
  assert.equal(composerActionWords("queue"), "Queue: starts after this task");
  assert.equal(composerActionWords("steer"), "Send now into the running task");
  assert.equal(composerActionWords("stop"), "Stop");
  assert.equal(composerActionWords("confirmEdit"), "Save the queued message");
  assert.equal(followUpTitle("steer"), "Steer now");
  assert.equal(followUpTitle("queue"), "Queue");
  assert.equal(followUpDetail("steer"), "Interrupt what the agent is doing");
  assert.equal(followUpDetail("queue"), "Run after the current turn");
  // The Turkish of Localizable.xcstrings, which i18n.js reads once the interface is Turkish.
  assert.equal(TR["composer.queue"], "Sıraya al: bu görevden sonra başlar");
  assert.equal(TR["composer.steer"], "Çalışan göreve şimdi gönder");
  assert.equal(TR["composer.saveQueued"], "Sıradaki mesajı kaydet");
  assert.equal(TR["composer.steerNow"], "Şimdi yönlendir");
  assert.equal(TR["composer.queueFollowUpHint"], "Bu tur bitince çalışır");
});
