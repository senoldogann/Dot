// The day on the home, and the owner's name. When a new chat shows the day (items 72 and 640, Settings › General › Chat),
// one line of now over the composer and the Today strip under it (what waits, what works, what is due, what was
// learned, what ended), read from `GET /activity` and kept fresh by the lifecycle stream. Without the day the home is the
// composer alone and `/activity` is not read at all. The owner's name (`shownOwner`) is the one the sidebar and Settings
// show. The words are pure functions of the activity, so they can be read alone.

import { activityRow, LIFECYCLE_KINDS } from "./activityrow.js";
import { api } from "./api.js";
import { debounce, el } from "./dom.js";
import { icon } from "./icons.js";
import { nestRows } from "./nesting.js";
import { readFolds, readPref, writePref } from "./prefs.js";
import { onChange, onLifecycle, onLiveRead, readFailed } from "./state.js";
import { t, tCount } from "./i18n.js";

const OWNER_KEY = "dot.owner";
// The first name of the owner's account on this Mac, as the daemon said it (assistant.js): the name shown until the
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

/** Your name, as the greeting says it; empty when you have not given one. */
export function ownerName() {
  const saved = readPref(OWNER_KEY);
  return saved === null ? "" : saved.trim();
}

/** The name shown for the owner: the one you gave, else your account's first name on this Mac, else none. */
export function shownOwner() {
  const given = ownerName();
  return given !== "" ? given : (readPref(MAC_OWNER_KEY) ?? "").trim();
}

/** Set your name; blank forgets it. Returns the name in use. */
export function setOwnerName(name) {
  writePref(OWNER_KEY, name.trim().slice(0, OWNER_CHARS));
  return ownerName();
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

/** Build the day of the home: `now` (the line of now, over the composer), `strip` (the Today strip, placed where the page
 * wants it) and `dispose()`. */
export function buildDay() {
  const now = el("p", { class: "home-now", "aria-live": "polite" }, t("presence.lookingAround"));
  const strip = el("section", { class: "home-today", "aria-label": t("presence.today"), hidden: true });
  let activity = null;
  let disposed = false;
  let folds = readFolds(FOLDS_KEY);
  // The sections whose "Show N more" was pressed: they show all their rows until the page is left.
  const opened = new Set();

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

  // The activity of the day is read again as a run's lifecycle changes and each time the stream is live: a run that
  // started while the page was connecting sent its event to nobody. The two reads of a moment are one.
  const loadSoon = debounce(load, 120);
  const stopChange = onChange(() => {
    if (activity !== null && activity.working.length > 0) {
      loadSoon();
    }
  });
  const stopLifecycle = onLifecycle((event) => {
    if (LIFECYCLE_KINDS.has(event.kind)) {
      loadSoon();
    }
  });
  const stopLive = onLiveRead(loadSoon);
  load();
  return {
    now,
    strip,
    dispose: () => {
      disposed = true;
      stopChange();
      stopLifecycle();
      stopLive();
    },
  };
}
