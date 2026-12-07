// The Mac at a glance (item 2834), the last section of the run's side panel: the Mac's processor load, memory and disk as
// three quiet rows, each a label, a thin bar and its value at the right (as a developer tool's system panel draws them).
// The daemon's `GET /api/system/stats` is read every few seconds, and only while someone can see the rows: the page is
// in front (`document.visibilityState`), the section is unfolded, the panel is shown (not hidden, not a drawer that is
// shut) and the rows are in view of the panel's scroll. Otherwise no request goes out, a read on its way is cancelled,
// and the next one is made as the rows come back into sight. The words and numbers are macstatswords.js's.

import { api } from "./api.js";
import { el } from "./dom.js";
import { t, uiLocale } from "./i18n.js";
import { panelSection } from "./panels.js";
import { readStats, statRows } from "./macstatswords.js";

export const POLL_MS = 5000;
const NONE = "–";
const ROWS = /** @type {const} */ (["cpu", "memory", "disk"]);

/** The name of a row, as the page says it. */
function rowName(id) {
  return id === "cpu" ? t("macStats.cpu") : id === "memory" ? t("macStats.memory") : t("macStats.disk");
}

/**
 * The section. Returns `{ element, dispose() }`; it reads nothing until its rows are in sight.
 */
export function macStatsPanel() {
  const rows = ROWS.map((id) => {
    const fill = el("span", { class: "mac-stat-fill" });
    const value = el("span", { class: "mac-stat-value", "aria-hidden": "true" }, NONE);
    // The bar is the row's meter for a screen reader: its label and what it says, while the words beside it are hidden
    // from it so that nothing is read twice.
    const bar = el("span", {
      class: "mac-stat-bar",
      role: "meter",
      "aria-label": rowName(id),
      "aria-valuemin": "0",
      "aria-valuemax": "100",
      "aria-valuetext": t("macStats.waiting"),
    }, fill);
    const item = el(
      "li",
      { class: "mac-stat", dataset: { stat: id } },
      el("span", { class: "mac-stat-label", "aria-hidden": "true" }, rowName(id)),
      bar,
      value,
    );
    return { id, item, fill, value, bar };
  });
  const problem = el("p", { class: "note warn", role: "status", hidden: true });
  const list = el("ul", { class: "mac-stats", "aria-label": t("macStats.title") }, ...rows.map((row) => row.item));
  const { element } = panelSection({ id: "mac-stats", title: t("macStats.title"), actions: null, body: [list, problem] });
  element.classList.add("mac-stats-section");

  /** Show `stats` (the daemon's, read) in the rows. */
  function paint(stats) {
    const shown = statRows(stats, uiLocale());
    const words = {
      cpu: {
        value: t("macStats.cpuValue", { percent: shown.cpu.percent }),
        spoken: t("macStats.cpuSpoken", { percent: shown.cpu.percent }),
        ratio: shown.cpu.ratio,
      },
      memory: {
        value: t("macStats.memoryValue", { used: shown.memory.used, total: shown.memory.total }),
        spoken: t("macStats.memorySpoken", { used: shown.memory.used, total: shown.memory.total }),
        ratio: shown.memory.ratio,
      },
      disk: {
        value: t("macStats.diskValue", { free: shown.disk.free }),
        spoken: t("macStats.diskSpoken", { volume: shown.disk.volume, free: shown.disk.free, total: shown.disk.total }),
        ratio: shown.disk.ratio,
      },
    };
    for (const row of rows) {
      const { value, spoken, ratio } = words[row.id];
      row.value.textContent = value;
      row.fill.style.width = `${(ratio * 100).toFixed(1)}%`;
      row.bar.setAttribute("aria-valuenow", String(Math.round(ratio * 100)));
      row.bar.setAttribute("aria-valuetext", spoken);
    }
    problem.hidden = true;
  }

  function unread() {
    problem.textContent = t("macStats.unread");
    problem.hidden = false;
  }

  // ---------------------------------------------------------------------------------------------- the reading
  let disposed = false;
  // Whether the rows are in sight of the panel (an unfolded, shown section, scrolled to); the observer says so.
  let inSight = false;
  let timer = null;
  let running = false;
  let controller = new AbortController();

  const wanted = () => !disposed && inSight && document.visibilityState === "visible";

  /** One read, and the next after POLL_MS while the rows stay in sight. */
  async function tick() {
    timer = null;
    if (running || !wanted()) {
      return;
    }
    running = true;
    const { signal } = controller;
    try {
      const stats = readStats(await api.get("/system/stats", { signal }));
      if (!signal.aborted) {
        if (stats === null) {
          unread();
        } else {
          paint(stats);
        }
      }
    } catch {
      if (!signal.aborted) {
        unread();
      }
    } finally {
      running = false;
      if (wanted() && timer === null) {
        timer = setTimeout(tick, POLL_MS);
      }
    }
  }

  /** Read now and go on while the rows are wanted; stop, and cancel a read on its way, when they are not. */
  function sync() {
    if (wanted()) {
      if (timer === null && !running) {
        tick();
      }
      return;
    }
    clearTimeout(timer);
    timer = null;
    controller.abort();
    controller = new AbortController();
    running = false;
  }

  const watcher = new IntersectionObserver((entries) => {
    inSight = entries[entries.length - 1].isIntersecting;
    sync();
  });
  watcher.observe(list);
  document.addEventListener("visibilitychange", sync);

  return {
    element,
    dispose: () => {
      disposed = true;
      watcher.disconnect();
      document.removeEventListener("visibilitychange", sync);
      sync();
    },
  };
}
