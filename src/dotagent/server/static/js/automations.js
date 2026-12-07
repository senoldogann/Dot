// The Automations of a chat (item 1334), a section of the run's side panel: the schedules and loops that belong to this
// chat, as a developer tool's Automations list shows them. A row is a calendar-clock mark with a green dot while the
// schedule is on, its title and, under it, how it repeats or when it runs and how it stands ("Every 6 hours · paused")
// and how its last run ended ("Last attempt succeeded · 09:00", in red when it failed: item 1355);
// a pencil that opens the schedule's editor on the Schedules page, a play that runs it now, and a switch that pauses it or puts
// it on again, which the scheduler reads at the schedule's next firing, and, for a loop made with "/loop", a "Stop
// repeating" that deletes it after asking (item 2782: nothing over the composer lists the loops any more). The head has
// a way to all the schedules. The daemon tells of no change of a schedule, so the rows are read again when the chat's
// runs come and go and as the page comes back. A chat with none shows no section.

import { api } from "./api.js";
import { automationWords } from "./automationwords.js";
import { clip, el, setText } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { capRows, panelSection } from "./panels.js";
import { onLifecycle, onLiveRead } from "./state.js";
import { attempt, confirmDialog, toast } from "./ui.js";

const TITLE_CHARS = 80;
const RUN_MOMENTS = new Set(["run_queued", "run_finished"]);
const READ_AGAIN_MS = 400;

/**
 * The section of the chat `threadId`. Returns `{ element, refresh(), start(), stop(), dispose() }`; `refresh()` reads
 * the list again and resolves to how many automations the chat has; it reads nothing until `start()`.
 */
export function automationsPanel({ threadId }) {
  const list = capRows(el("ul", { class: "automation-list" }));
  const problem = el("p", { class: "note warn", hidden: true });
  const count = el("span", { class: "automation-count", hidden: true });
  const manage = el(
    "a",
    { class: "icon-btn automation-manage", href: "#/settings/schedules", title: t("automations.manage"), "aria-label": t("automations.manage") },
    icon("sliders"),
  );
  const { element } = panelSection({
    id: "automations",
    title: el("span", null, t("automations.title"), count),
    actions: manage,
    body: [problem, list],
  });
  element.classList.add("automations");
  element.setAttribute("aria-label", t("automations.region"));
  element.hidden = true;
  let disposed = false;
  // The schedules a request is out for, so that a second press waits for the first.
  const busy = new Set();

  function row({ schedule: view, loop }, now) {
    const record = view.record;
    const words = automationWords(view, loop, now);
    const dot = el("span", { class: "automation-dot", "data-state": words.failed ? "failed" : words.active ? "on" : "off", "aria-hidden": "true" });
    const mark = el("span", { class: "automation-mark" }, icon("calendarClock"), dot);
    const title = el("span", { class: "automation-title" }, clip(words.title, TITLE_CHARS));
    const line = el("span", { class: "automation-line" }, words.line);
    const last =
      words.last === "" ? null : el("span", { class: "automation-last", "data-failed": String(words.failed) }, words.last);
    const edit = el(
      "a",
      {
        class: "icon-btn automation-edit",
        href: `#/settings/schedules/${encodeURIComponent(record.id)}`,
        title: t("automations.edit"),
        "aria-label": t("automations.editLabel", { name: words.title }),
      },
      icon("pencil"),
    );
    const play = el(
      "button",
      {
        class: "icon-btn automation-run",
        type: "button",
        title: t("automations.run"),
        "aria-label": t("automations.runLabel", { name: words.title }),
        disabled: words.running,
        onclick: () => attempt(() => runNow(view, words.title)),
      },
      icon("play"),
    );
    const toggle = el("button", {
      class: "switch automation-switch",
      type: "button",
      role: "switch",
      "aria-checked": String(record.enabled),
      "aria-label": t(record.enabled ? "automations.switchOff" : "automations.switchOn", { name: words.title }),
      title: words.done ? t("automations.doneHint") : t(record.enabled ? "automations.pause" : "automations.resume"),
      disabled: words.done,
      onclick: () => attempt(() => flip(view)),
    });
    // A loop is ended for good, not paused: its Stop repeating deletes the schedule. Another row keeps the place, so that
    // the pencils, the plays and the switches of the rows stand in columns.
    const end = loop
      ? el(
          "button",
          {
            class: "icon-btn automation-stop",
            type: "button",
            title: t("loops.stop"),
            "aria-label": t("loops.stopLabel", { name: words.title }),
            onclick: () => attempt(() => stopLoop(view, words.title)),
          },
          icon("x"),
        )
      : el("span", { class: "automation-stop-gap", "aria-hidden": "true" });
    return el(
      "li",
      { class: "automation-row", "data-schedule": record.id, "data-loop": String(loop), title: record.name },
      mark,
      el("span", { class: "automation-text" }, title, line, last),
      edit,
      play,
      end,
      toggle,
    );
  }

  function paint(items) {
    const now = Date.now() / 1000;
    list.replaceChildren(...items.map((item) => row(item, now)));
    setText(count, items.length === 0 ? "" : String(items.length));
    count.hidden = items.length === 0;
    problem.hidden = true;
    element.hidden = items.length === 0;
  }

  // The newest read paints: the first live's read may answer before the one the page took as it opened.
  let reads = 0;

  async function load() {
    const mine = ++reads;
    try {
      const items = await api.get(`/threads/${encodeURIComponent(threadId)}/automations`);
      if (disposed || mine !== reads) {
        return 0;
      }
      paint(items);
      return items.length;
    } catch (error) {
      if (disposed || mine !== reads) {
        return 0;
      }
      setText(problem, t("automations.unread", { problem: error.message }));
      problem.hidden = false;
      element.hidden = false;
      return 0;
    }
  }

  /** Switch the schedule off or on; the scheduler reads it at the schedule's next firing. */
  async function flip(view) {
    const id = view.record.id;
    if (busy.has(id)) {
      return;
    }
    busy.add(id);
    try {
      await api.post(`/schedules/${encodeURIComponent(id)}/${view.record.enabled ? "disable" : "enable"}`, null);
    } finally {
      busy.delete(id);
      await load();
    }
  }

  /** Delete the loop once the owner has said so; the task at work goes on. */
  async function stopLoop(view, name) {
    const confirmed = await confirmDialog({
      title: t("loops.stopTitle"),
      message: t("loops.stopMessage", { name: clip(name, TITLE_CHARS) }),
      confirmLabel: t("loops.stop"),
      danger: true,
      focusCancel: true,
    });
    if (!confirmed) {
      return;
    }
    await api.del(`/schedules/${encodeURIComponent(view.record.id)}`);
    await load();
  }

  /** Start a run of the schedule now, as its time would; its time and its switch stay as they are. */
  async function runNow(view, name) {
    const id = view.record.id;
    if (busy.has(id)) {
      return;
    }
    busy.add(id);
    try {
      await api.post(`/schedules/${encodeURIComponent(id)}/run`, null);
      toast("ok", t("automations.started", { name: clip(name, TITLE_CHARS) }));
    } finally {
      busy.delete(id);
      await load();
    }
  }

  // The runs' moments of one burst are read as one; a stop drops a read still waiting.
  let readTimer = null;
  function readAgain() {
    clearTimeout(readTimer);
    readTimer = setTimeout(() => {
      readTimer = null;
      load();
    }, READ_AGAIN_MS);
  }
  // While the section is in the panel (item 2173: one the viewer hid reads nothing): what it listens to, to stop it.
  let stops = [];

  /** Read the list now and again as the chat's runs come and go, and each time the stream is live or asks for the reads
   * again (a run may have started before this page followed it). */
  function start() {
    if (stops.length > 0 || disposed) {
      return;
    }
    stops = [
      onLifecycle((event) => {
        if (RUN_MOMENTS.has(event.kind)) {
          readAgain();
        }
      }),
      onLiveRead(load),
    ];
    load();
  }

  /** Read it no more until `start()`. */
  function stop() {
    clearTimeout(readTimer);
    readTimer = null;
    for (const stopOne of stops) {
      stopOne();
    }
    stops = [];
  }

  return {
    element,
    refresh: load,
    start,
    stop,
    dispose: () => {
      disposed = true;
      stop();
    },
  };
}
