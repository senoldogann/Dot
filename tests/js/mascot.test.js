// Dot's mascot (item 3009): the state it shows follows what the live line says the run does (workstatus.js
// `lineActivity`), the run's end and the owner's words in the composer (mascot.js `mascotState`); so do the status word
// under Dot's name and the typing bubble.

import assert from "node:assert/strict";
import { test } from "node:test";

import { MASCOT_STATES, mascotState, mascotStatusKey, typingShown } from "../../src/dotagent/server/static/js/mascot.js";
import { lineActivity } from "../../src/dotagent/server/static/js/workstatus.js";

test("a run at work thinks on its model's turn, waits on the owner, and works at everything else", () => {
  for (const activity of ["queued", "typing", "thinking"]) {
    assert.equal(mascotState(activity, false, "running"), "thinking", activity);
  }
  for (const activity of ["waiting", "away"]) {
    assert.equal(mascotState(activity, true, "running"), "waiting", activity);
  }
  for (const activity of ["command", "read", "search", "browser", "helper", "writing", "steps"]) {
    assert.equal(mascotState(activity, false, "running"), "working", activity);
  }
  assert.equal(mascotState("stopping", false, "running"), "idle");
  // The owner's words while the run works do not take it from its work.
  assert.equal(mascotState("command", true, "running"), "working");
});

test("a run that is over is done, waits on the owner's answer, or rests; the owner's words make it listen", () => {
  assert.equal(mascotState("over", false, "done"), "done");
  assert.equal(mascotState("over", false, "waiting"), "waiting");
  assert.equal(mascotState("over", false, "failed"), "idle");
  assert.equal(mascotState("over", false, "cancelled"), "idle");
  assert.equal(mascotState("over", true, "done"), "listening");
});

test("every state the mascot shows is one of its pictures", () => {
  const shown = new Set();
  for (const activity of ["over", "queued", "waiting", "stopping", "command"]) {
    for (const composing of [false, true]) {
      for (const ended of ["done", "waiting", "failed"]) {
        shown.add(mascotState(activity, composing, ended));
      }
    }
  }
  assert.deepEqual([...shown].sort(), [...MASCOT_STATES].sort());
});

test("the line's activity is over off work, its state when it has one, writing while words stream, else its kind", () => {
  assert.equal(lineActivity(false, "", false, "command"), "over");
  assert.equal(lineActivity(true, "waiting", true, "command"), "waiting");
  assert.equal(lineActivity(true, "", true, "command"), "writing");
  assert.equal(lineActivity(true, "", false, "search"), "search");
});

test("the status word says the kind of work, a picture made is drawing, and none is said once the run is over", () => {
  assert.equal(mascotStatusKey("search"), "mascot.searching");
  assert.equal(mascotStatusKey("draw"), "mascot.drawing");
  assert.equal(mascotStatusKey("typing"), "mascot.thinking");
  assert.equal(mascotStatusKey("waiting"), "mascot.waitingForYou");
  // A kind with no word of its own is working.
  assert.equal(mascotStatusKey("app"), "mascot.working");
  assert.equal(mascotStatusKey("over"), null);
});

test("the typing bubble shows only with the mascot on and Dot at its own work", () => {
  for (const activity of ["queued", "typing", "thinking", "command", "search", "draw", "helper"]) {
    assert.equal(typingShown(activity, true), true, activity);
    assert.equal(typingShown(activity, false), false, activity);
  }
  for (const activity of ["over", "writing", "waiting", "away", "stopping"]) {
    assert.equal(typingShown(activity, true), false, activity);
    assert.equal(typingShown(activity, false), false, activity);
  }
});
