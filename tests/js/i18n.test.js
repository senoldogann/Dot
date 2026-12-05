// The interface's words in two languages (i18n.js): the Turkish catalogue has every English key and no other, each
// sentence keeps the places its English one fills, and a place left without a value is an error, never a blank.

import assert from "node:assert/strict";
import test from "node:test";

import { fill, t, uiLanguage, uiLocale } from "../../src/dotagent/server/static/js/i18n.js";
import { EN } from "../../src/dotagent/server/static/js/lang/en.js";
import { TR } from "../../src/dotagent/server/static/js/lang/tr.js";

/** The `{name}` places of a sentence, sorted. */
function places(text) {
  return [...text.matchAll(/\{(\w+)\}/g)].map((found) => found[1]).sort();
}

test("both catalogues have the same keys", () => {
  assert.deepEqual(Object.keys(TR).sort(), Object.keys(EN).sort());
});

test("each Turkish sentence fills the places its English one fills, and none is empty", () => {
  for (const [key, english] of Object.entries(EN)) {
    assert.deepEqual(places(TR[key]), places(english), key);
    assert.notEqual(TR[key].trim(), "", key);
    assert.notEqual(english.trim(), "", key);
  }
});

test("work handed on is a helper's in plain words, never a subagent, a child or a delegate (item 2002)", () => {
  for (const [key, english] of Object.entries(EN)) {
    assert.doesNotMatch(english, /subagent|child task|child run|(?<!\{)\bdelegat/i, key);
    assert.doesNotMatch(TR[key], /alt ajan|alt görev|devret/i, key);
  }
  assert.equal(EN["capsule.waitMany"], "Waiting for {count} helpers");
  assert.equal(TR["capsule.waitMany"], "{count} yardımcı bekleniyor");
  assert.equal(EN["tools.delegate"], "Handed to a helper");
  assert.equal(TR["tools.delegate"], "Bir yardımcıya verildi");
});

test("the line and a finished run's fold say Dot Next's words, in both languages (item 2662)", () => {
  // WorkLineView.swift, WorkLog.swift's fold and their Localizable.xcstrings.
  assert.equal(EN["work.waitingOn"], "Waiting · {what}");
  assert.equal(TR["work.waitingOn"], "Bekliyor · {what}");
  assert.equal(EN["timeline.workedFor"], "Worked for {took}");
  assert.equal(TR["timeline.workedFor"], "{took} çalıştı");
  // The shapes of durationWords: "14s", "2m 14s", "1h 47m 23s".
  assert.equal(EN["work.tookSeconds"], "{count}s");
  assert.equal(TR["work.tookSeconds"], "{count} sn");
  assert.equal(EN["work.tookMinutes"], "{minutes}m {seconds}s");
  assert.equal(TR["work.tookMinutes"], "{minutes} dk {seconds} sn");
  assert.equal(TR["work.tookHours"], "{hours} sa {minutes} dk");
});

test("the composer's one button and the model chip say Dot Next's words, in both languages (item 2664)", () => {
  // ChatRules.swift's composerButtons and composerActionWords, and the chip's "Model: %@" with its hint.
  assert.equal(EN["composer.send"], "Send");
  assert.equal(TR["composer.send"], "Gönder");
  assert.equal(EN["composer.queue"], "Queue: starts after this task");
  assert.equal(TR["composer.queue"], "Sıraya al: bu görevden sonra başlar");
  assert.equal(EN["composer.steer"], "Send now into the running task");
  assert.equal(TR["composer.steer"], "Çalışan göreve şimdi gönder");
  assert.equal(EN["composer.saveQueued"], "Save the queued message");
  assert.equal(EN["composer.steerNowHint"], "Interrupt what the agent is doing");
  assert.equal(TR["composer.queueFollowUpHint"], "Bu tur bitince çalışır");
  assert.equal(EN["choices.modelChip"], "Model: {model}");
  assert.equal(TR["choices.modelChip"], "Model: {model}");
  assert.equal(EN["choices.modelChipHint"], "Opens the chat's settings");
  assert.equal(TR["choices.modelChipHint"], "Sohbetin ayarlarını açar");
  assert.equal(t("choices.modelChip", { model: "Muse Spark 1.3 · Medium · Fast" }), "Model: Muse Spark 1.3 · Medium · Fast");
});

test("a page that chose no language reads English, its dates as Dot's English writes them", () => {
  assert.equal(uiLanguage(), "en");
  assert.equal(uiLocale(), "en-GB");
  assert.equal(t("intent.steer"), "Add to task");
  assert.equal(t("capsule.queued", { count: 3 }), "3 queued");
});

test("a place without its value is an error, not a blank on the screen", () => {
  assert.throws(() => fill("{count} queued", {}, "capsule.queued"), /need a value for \{count\}/);
  assert.equal(fill("{a} and {b}", { a: 1, b: "two" }, "key"), "1 and two");
});

test("no Turkish sentence glues a suffix to a name the owner chose", () => {
  // Dot's name is the owner's (item 420): "{name}'a" is right for "Dot" and wrong for "Nova" ("Nova'ya").
  const glued = Object.entries(TR).filter(([, text]) => /\{name\}['’][\p{L}]/u.test(text));
  assert.deepEqual(glued, []);
});

test("the group of chats resting past a week is not called the finished ones", () => {
  assert.equal(t("side.settled"), "Settled");
  assert.notEqual(TR["side.settled"], "Tamamlananlar", "Settled holds chats resting past a week, not finished ones");
});

test("a message's menu says Dot Next's words, in both languages (item 2665)", () => {
  // MessageSheet.swift and Quote.swift, and their Localizable.xcstrings.
  assert.equal(EN["messages.quote"], "Quote");
  assert.equal(TR["messages.quote"], "Alıntıla");
  assert.equal(EN["messages.copyMessage"], "Copy the text");
  assert.equal(TR["messages.copyMessage"], "Metni kopyala");
  assert.equal(EN["outcome.copy"], "Copy");
  assert.equal(TR["outcome.copy"], "Kopyala");
  assert.equal(EN["sheet.readAloud"], "Read aloud");
  assert.equal(TR["sheet.readAloud"], "Sesli oku");
  assert.equal(EN["messages.removeQuote"], "Remove the quote");
  assert.equal(TR["messages.removeQuote"], "Alıntıyı kaldır");
  assert.equal(EN["messages.quoted"], "Quote: {quote}");
  assert.equal(TR["messages.quoted"], "Alıntı: {quote}");
});
