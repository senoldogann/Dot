// Dot's mascot (item 3009, the owner's asks of 2026-12-08 and 2026-12-09): the plush character the owner chose, in the
// middle of a chat's top bar, as a messaging app's contact: a round avatar, Dot's name under it, and under the name a
// small status word with its emoji ("🔎 Searching", "🎨 Drawing"; none while Dot rests). The avatar is one of six
// pictures of the owner's (static/mascot/<state>.webp, as Dot Next's `Mascot-<state>` images): idle, thinking,
// working, listening (the owner writes to it), waiting for the owner, and done. Both follow the run's real state, as
// the live line tells it (workstatus.js `lineActivity`), and the composer's words.
//
// It costs a change of an attribute and a word: every picture stands in place and run.css cross-fades to the one the
// state names and moves it with transforms alone (a breath while Dot is busy, one hop when it is done); nothing runs on a
// timer, and a still state is still, as the live line is (item 1932). With the system's reduced motion, or Settings ›
// Appearance › Faces that move off, the pictures change at once and never move.

import { el, setText } from "./dom.js";
import { t } from "./i18n.js";

/** The mascot's states, each one picture of the owner's. */
export const MASCOT_STATES = ["idle", "thinking", "working", "listening", "waiting", "done"];

/** The side of the avatar in CSS pixels; its pictures are three times that. */
const SIDE_PX = 40;

// The status word of each activity of the live line (workstatus.js `lineActivity`), its emoji first; an activity not
// here ("over") says none.
/** @type {Record<string, import("./i18n.js").WordKey>} */
const STATUS_WORDS = {
  queued: "mascot.thinking",
  typing: "mascot.thinking",
  thinking: "mascot.thinking",
  search: "mascot.searching",
  page: "mascot.reading",
  read: "mascot.reading",
  write: "mascot.writing",
  writing: "mascot.writing",
  draw: "mascot.drawing",
  browser: "mascot.browsing",
  desktop: "mascot.usingTheMac",
  schedule: "mascot.planning",
  memory: "mascot.remembering",
  helper: "mascot.withAHelper",
  waiting: "mascot.waitingForYou",
  away: "mascot.waitingForYou",
  stopping: "mascot.stopping",
  command: "mascot.working",
  other: "mascot.working",
  steps: "mascot.working",
};

// The activities the typing bubble stands aside in: no run at work, its words streaming in sight, a wait on the owner, a
// Stop that has not landed.
const UNTYPED = new Set(["over", "writing", "waiting", "away", "stopping"]);

/**
 * What the mascot shows (pure): `activity` is what the run does now (workstatus.js `lineActivity`: "over" once it is
 * not at work), `composing` whether the owner's words wait in the composer, and `ended` the status the run ended with
 * ("done", "waiting", "failed", ...). At work: its model's turn ("queued", "typing", "thinking") is thinking, a wait on
 * the owner ("waiting", "away") waiting, a Stop that has not landed idle, and the rest (a call, words streaming, a
 * helper) working. Over: the owner writing is listening, a run that ended done is done, one that ended waiting on the
 * owner's answer waiting, and the rest idle.
 */
export function mascotState(activity, composing, ended) {
  if (activity === "over") {
    if (composing) {
      return "listening";
    }
    return ended === "done" ? "done" : ended === "waiting" ? "waiting" : "idle";
  }
  if (activity === "queued" || activity === "typing" || activity === "thinking") {
    return "thinking";
  }
  if (activity === "waiting" || activity === "away") {
    return "waiting";
  }
  return activity === "stopping" ? "idle" : "working";
}

/** The key of the status word under Dot's name for `activity` (pure), or null while Dot is at no work: a kind of work
 * with no word of its own is "Working". */
export function mascotStatusKey(activity) {
  if (activity === "over") {
    return null;
  }
  return STATUS_WORDS[activity] ?? STATUS_WORDS.other;
}

/** Whether to show the mascot's typing bubble: while a run works without streaming its answer, waiting on the owner
 * or stopping. Turning the mascot off leaves the ordinary work line to say what the run does. */
export function typingShown(activity, showsMascot) {
  return showsMascot && !UNTYPED.has(activity);
}

/** The avatar in `state`, hidden from a screen reader: every picture stands in place, the state's in sight. */
function avatar(state, moving) {
  const element = el(
    "span",
    { class: "dot-mascot", "aria-hidden": "true", "data-testid": "dot-mascot", dataset: { state } },
    ...MASCOT_STATES.map((pose) =>
      el("img", { class: "dot-mascot-pose", src: `/mascot/${pose}.webp`, alt: "", width: SIDE_PX, height: SIDE_PX, decoding: "async", draggable: "false", dataset: { pose } }),
    ),
  );
  element.toggleAttribute("data-still", !moving);
  // The state it opened in makes no move of its own: a chat opened on a finished run does not hop. The first change of
  // state takes the mark away.
  element.toggleAttribute("data-opened", true);
  return element;
}

/**
 * The bar's middle for a chat with Dot: the avatar in `state` on its round ground, `name` under it and the status word
 * of `activity` under the name. `moving` is whether faces move here (Settings › Appearance › Faces that move).
 * `show(state, activity)` changes the picture and the word only where they change; the move a still state makes as it
 * comes (done's hop, waiting's nudge) plays on a change alone, as Dot Next's does.
 */
export function createMascotHead(name, state, activity, moving) {
  const face = avatar(state, moving);
  const status = el("span", { class: "mascot-status", "data-testid": "mascot-status" });
  const element = el(
    "div",
    { class: "mascot-head" },
    el("span", { class: "mascot-ring" }, face),
    el("span", { class: "stage-name mascot-name" }, name),
    status,
  );
  function show(next, now) {
    if (face.dataset.state !== next) {
      face.dataset.state = next;
      face.removeAttribute("data-opened");
    }
    const key = mascotStatusKey(now);
    setText(status, key === null ? "" : t(key));
  }
  show(state, activity);
  return { element, show };
}
