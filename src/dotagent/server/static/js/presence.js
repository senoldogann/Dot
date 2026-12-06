// Dot's presence on the home (item 72): the face in its state and a greeting by the hour with your name, from the
// snapshot; and, when a new chat shows the day (item 640, Settings › General › Chat), one line of now and the Today strip
// (what waits, what works, what is due, what was learned, what ended), read from `GET /activity` and kept fresh by the
// lifecycle stream. Without the day `/activity` is not read at all. The words are pure functions of the activity, so
// they can be read alone.

import { activityRow, LIFECYCLE_KINDS } from "./activityrow.js";
import { api } from "./api.js";
import { debounce, el } from "./dom.js";
import { liveFace, setActorState } from "./actors.js";
import { dotName, overallState } from "./face.js";
import { icon } from "./icons.js";
import { nestRows } from "./nesting.js";
import { readFolds, readPref, writePref } from "./prefs.js";
import { getSnapshot, onChange, onLifecycle, onLiveRead, readFailed } from "./state.js";
import { t, tCount } from "./i18n.js";

const OWNER_KEY = "dot.owner";
// The first name of the owner's account on this Mac, as the daemon said it (assistant.js): the greeting's name until the
// owner gives one.
export const MAC_OWNER_KEY = "dot.owner.mac";
export const OWNER_CHARS = 40;
// How many rows a section of the strip shows before its "Show N more" (item 364): two, so the strip stays short under the
// composer (item 124).
const ROWS_SHOWN = 2;
// Which sections of the strip the owner folded, kept between visits.
const FOLDS_KEY = "dot.homeFolds";
const SECTIONS = [
  { key: "waiting", title: t("presence.waitsForYou") },
  { key: "working", title: t("presence.working") },
  { key: "due", title: t("presence.dueToday") },
  { key: "learned_today", title: t("presence.learnedToday") },
  { key: "recent", title: t("presence.endedToday") },
];
const VERB_OF_STATE = {
  idle: t("presence.whatShouldIWorkOn"),
  working: t("presence.iMOnItAnything"),
  waiting: t("presence.somethingWaitsForYou"),
};

/** Your name, as the greeting says it; empty when you have not given one. */
export function ownerName() {
  const saved = readPref(OWNER_KEY);
  return saved === null ? "" : saved.trim();
}

/** The name the greeting says: the one you gave, else your account's first name on this Mac, else none. */
export function shownOwner() {
  const given = ownerName();
  return given !== "" ? given : (readPref(MAC_OWNER_KEY) ?? "").trim();
}

/** Set your name; blank forgets it. Returns the name in use. */
export function setOwnerName(name) {
  writePref(OWNER_KEY, name.trim().slice(0, OWNER_CHARS));
  return ownerName();
}

/** The greeting for `hour` (0 to 23), with `owner` when there is one, and the verb of the face's `state`. */
export function greeting(hour, owner, state) {
  const time = hour < 5 ? t("presence.hello") : hour < 12 ? t("presence.goodMorning") : hour < 18 ? t("presence.goodAfternoon") : t("presence.goodEvening");
  const salute = owner === "" ? `${time}.` : `${time}, ${owner}.`;
  return `${salute} ${VERB_OF_STATE[state] ?? VERB_OF_STATE.idle}`;
}

function count(n, one, many) {
  return n === 1 ? `1 ${one}` : `${n} ${many}`;
}

/** One line of now from the activity: what works, what waits, what ended, what was learned, what is due; a quiet day says so. */
function nowLine(activity) {
  const parts = [];
  // Every row of the working section is a run at work (item 608).
  const runs = activity.working.length;
  if (runs > 0) {
    parts.push(t("presence.workingOnTasks", { tasks: tCount(runs, "presence.countTask", "presence.countTasks") }));
  }
  if (activity.waiting.length > 0) {
    parts.push(activity.waiting.length === 1 ? t("presence.1WaitsForYou") : t("presence.lengthWaitForYou", { length: activity.waiting.length }));
  }
  if (activity.recent.length > 0) {
    parts.push(t("presence.lengthEndedToday", { length: activity.recent.length }));
  }
  const lessons = activity.learned_today.filter((row) => row.kind === "lesson").length;
  if (lessons > 0) {
    parts.push(count(lessons, "lesson", "lessons"));
  }
  if (activity.learned_today.some((row) => row.kind === "journal")) {
    parts.push(t("presence.theDaySJournal"));
  }
  if (activity.due.length > 0) {
    parts.push(t("presence.thingsDueToday", { things: tCount(activity.due.length, "presence.countThing", "presence.countThings") }));
  }
  return parts.length === 0 ? t("presence.aQuietDaySoFar") : parts.join(" · ");
}

/** The sections of the Today strip that have rows: `{ key, title, count, rows, rest }`. `rows` are the section's first
 * two and `rest` the others its "Show N more" opens, each a run without the runs it delegated; `count` is how many `rows`
 * and `rest` hold together, so the title counts what the section shows. */
function todaySections(activity) {
  return SECTIONS.map(({ key, title }) => ({ key, title, all: activity[key] }))
    .filter(({ all }) => all.length > 0)
    .map(({ key, title, all }) => {
      // A run another run delegated is no row of its own, under its parent or not (item 1074: a work order's attempt
      // outlives the lead's turn that gave it).
      const runs = nestRows(all)
        .map(({ row }) => row)
        .filter((row) => row.parent_run_id === null);
      return { key, title, count: runs.length, rows: runs.slice(0, ROWS_SHOWN), rest: runs.slice(ROWS_SHOWN) };
    });
}

// Where the face looks while the composer has the focus (down at it), and for how long it stays attentive after a
// keystroke, and excited after a send.
const AT_THE_COMPOSER = { yaw: 0, pitch: -34, mix: 1, spin: 0, wander: 0.2 };
const TYPING_MS = 1500;
const SENDING_MS = 1500;

/** Build the presence: `element` (the face, the greeting and, with `day`, the now line), `strip` (the Today strip, placed
 * where the page wants it), `listen` (`{ focus(on), typing(), sending() }`: the face looks down at the composer while it
 * has the focus, goes attentive as the owner types and excited for a moment on send), and `dispose()`. Without `day` (a
 * new chat that does not show the day, Settings › General › Chat) the now line is left out with the strip: it is the
 * day in one line.
 * @param {{ day?: boolean }} [options] */
export function buildPresence({ day = true } = {}) {
  // Dot's face moves here (item 103), with a wink now and then at rest.
  const live = liveFace("dot", overallState(getSnapshot()), null, 96);
  const face = live.element;
  const name = el("div", { class: "home-name" }, dotName());
  let hello = el("p", { class: "home-greeting" });
  let welcomed = false;
  const now = el("p", { class: "home-now", "aria-live": "polite" }, t("presence.lookingAround"));
  const element = el("div", { class: "home-who" }, face, name, hello, day ? now : null);
  const strip = el("section", { class: "home-today", "aria-label": t("presence.today"), hidden: true });
  let activity = null;
  let disposed = false;
  let moodTimer = 0;
  let folds = readFolds(FOLDS_KEY);
  // The sections whose "Show N more" was pressed: they show all their rows until the page is left.
  const opened = new Set();

  function expressFor(expression, ms) {
    clearTimeout(moodTimer);
    live.express(expression);
    moodTimer = setTimeout(() => live.express(null), ms);
  }
  const listen = {
    focus: (on) => live.look(on ? AT_THE_COMPOSER : null),
    typing: () => expressFor("attentive", TYPING_MS),
    sending: () => expressFor("excited", SENDING_MS),
  };

  function paintGreeting(snapshot) {
    const state = overallState(snapshot);
    setActorState(face, state);
    if (!welcomed) {
      hello.textContent = greeting(new Date().getHours(), shownOwner(), state);
    }
  }

  function toggleFold(key) {
    folds = { ...folds, [key]: folds[key] !== true };
    writePref(FOLDS_KEY, JSON.stringify(folds));
    paintStrip();
    // The paint replaced the title that had the focus: the new one takes it, so the keyboard stays where it was.
    strip.querySelector(`[data-section="${key}"] .home-today-title`)?.focus();
  }

  function openSection(key) {
    opened.add(key);
    paintStrip();
    // The button that had the focus is gone: the section's first new row takes it.
    strip.querySelectorAll(`[data-section="${key}"] .home-today-list > *`)[ROWS_SHOWN]?.focus();
  }

  function paintStrip() {
    if (activity === null) {
      return;
    }
    now.textContent = nowLine(activity);
    const sections = todaySections(activity);
    strip.hidden = sections.length === 0;
    strip.replaceChildren(
      ...sections.map(({ key, title, count: sectionCount, rows, rest }) => {
        const folded = folds[key] === true;
        return el(
          "div",
          { class: "home-today-section", "data-section": key },
          el(
            "h2",
            { class: "section-label" },
            el(
              "button",
              { class: "home-today-title", type: "button", "aria-expanded": folded ? "false" : "true", onclick: () => toggleFold(key) },
              icon("chevron"),
              `${title} `,
              el("span", { class: "home-today-count" }, String(sectionCount)),
            ),
          ),
          folded
            ? null
            : el(
                "div",
                { class: "home-today-list" },
                ...(opened.has(key) ? [...rows, ...rest] : rows).map((row) => activityRow(row, false)),
                rest.length === 0 || opened.has(key)
                  ? null
                  : el("button", { class: "activity-row home-today-more", type: "button", onclick: () => openSection(key) }, t("presence.showLengthMore", { length: rest.length })),
              ),
        );
      }),
    );
  }

  // The newest read paints: the first live's read may answer before the one the page took as it opened.
  let reads = 0;

  async function load() {
    if (disposed) {
      return;
    }
    const mine = ++reads;
    try {
      const fresh = await api.get("/activity");
      if (disposed || mine !== reads) {
        return;
      }
      activity = fresh;
      paintStrip();
    } catch (error) {
      if (disposed || mine !== reads) {
        return;
      }
      if (activity === null) {
        console.warn("the activity of the home could not be loaded", error);
        now.textContent = t("presence.iCouldNotReadWhat");
      } else {
        readFailed("readFailed.presence", error);
      }
    }
  }

  // The snapshot changes as the stream comes live and the registry reads on the same live: the two reads of a moment
  // are one.
  const loadSoon = debounce(load, 120);

  paintGreeting(getSnapshot());
  const stopChange = onChange((snapshot) => {
    paintGreeting(snapshot);
    if (activity !== null && activity.working.length > 0) {
      loadSoon();
    }
  });
  // Without the day (item 640) nothing on the page shows what /activity says: it is not read, nor read again, so a read
  // that fails tells the owner nothing about what they cannot see. The greeting and the face go by the snapshot.
  const stopLifecycle = day
    ? onLifecycle((event) => {
        if (LIFECYCLE_KINDS.has(event.kind)) {
          loadSoon();
        }
      })
    : () => undefined;
  // The activity of the day is read again each time the stream is live: a run that started while the page was
  // connecting sent its event to nobody.
  const stopLive = day ? onLiveRead(loadSoon) : () => undefined;
  if (day) {
    load();
  }
  return {
    element,
    strip,
    listen,
    /** Put `node` in the place of the greeting by the hour (Dot's welcome on an empty home, item 2184): the face and
     * the name stay, and the greeting is no longer painted. */
    showGreeting: (node) => {
      hello.replaceWith(node);
      hello = node;
      welcomed = true;
    },
    /** Paint the names again: the owner changed what Dot is called or what it calls them (item 420), maybe on
     * another page a moment ago, whose save lands after this one was drawn. */
    renamed: () => {
      name.textContent = dotName();
      paintGreeting(getSnapshot());
    },
    dispose: () => {
      disposed = true;
      clearTimeout(moodTimer);
      live.dispose();
      stopChange();
      stopLifecycle();
      stopLive();
    },
  };
}
