import assert from "node:assert/strict";
import { test } from "node:test";

import { answerWords, goalCheckNote, messageWords } from "../../src/dotagent/server/static/js/answerwords.js";

test("item 2130: the goal check's note under a run's words is not the answer's", () => {
  const marked = "The site is ready to publish.\n\n---\nGoal check: the goal waits on the owner, who is asked above, not on the run. ";
  assert.equal(answerWords(marked), "The site is ready to publish.");
  assert.equal(answerWords("No note here."), "No note here.");
  // A rule the answer drew itself is the answer's: only the mark with its words is the note.
  assert.equal(answerWords("Part one\n\n---\nPart two"), "Part one\n\n---\nPart two");
});

test("item 2130: the goal check's last note is the run panel's", () => {
  const marked = "Done.\n\n---\nGoal check: the goal waits on the owner, who is asked above, not on the run. Two choices. ";
  assert.equal(goalCheckNote(marked), "the goal waits on the owner, who is asked above, not on the run. Two choices.");
  assert.equal(goalCheckNote("Done."), "");
});

test("item 2888: the run an answer started shows the answer alone as the owner's message", () => {
  const request = "Boş yer aç: önbellekleri ve eski yükleyicileri Çöp'e taşı.";
  assert.equal(messageWords(`${request}\n\n(Answer to a question of the run) Evet, ikisini de taşı`), "Evet, ikisini de taşı");
  // A run an answer started from a run an answer started shows the newest answer.
  assert.equal(messageWords(`${request}\n\n(Answer to a question of the run) Evet\n\n(Answer to a question of the run) Hayır`), "Hayır");
  assert.equal(messageWords(request), request);
});
