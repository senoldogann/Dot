// Settings › Maintenance › Speed (item 2003): where the runs' seconds went in the last 24 hours or 7 days, stage by
// stage, as `dotx perf` prints it: the start of a run, the time between two steps (and Dot's own part of it), the model
// calls by model and purpose, the first word of a step's reply and the tools. Each row: how many, the 50th, 95th and
// 99th percentiles, the longest and how many took over 3 s (dotagent/store/perf.py). Read when the page is opened.
// Day by day (item 2305): each day's numbers the daemon keeps (dotagent/store/daily.py), the last 14 days of each as a
// bar a day, today's value and how it moved since yesterday, in plain words (dailyrules.js).

import { api } from "../api.js";
import { DAILY_DAYS, DAILY_GROUPS, DAILY_LINES, barHeights, changeOf, formatDelta, formatValue, seriesOf } from "../dailyrules.js";
import { el, svg } from "../dom.js";
import { t, tCount } from "../i18n.js";
import { icon } from "../icons.js";
import { inlineError, inlineLoading, pageHead, segmented } from "../panels.js";
import { scrollCue } from "../scrollcue.js";
import { attempt } from "../ui.js";

/** @typedef {"start" | "start_read" | "gap" | "gap_daemon" | "model" | "first_token" | "tool"} PerfStage */
/** @typedef {{ stage: PerfStage, name: string, n: number, p50: number, p95: number, p99: number, max: number, over_3s: number }} PerfRow */
/** @typedef {{ window: "24h" | "7d", since: number, until: number, runs: number, rows: PerfRow[] }} PerfTable */

/** The heading of each stage, in the order the daemon lists them. @type {Record<PerfStage, import("../i18n.js").WordKey>} */
const STAGE_TITLES = {
  start: "speed.stageStart",
  start_read: "speed.stageStartRead",
  gap: "speed.stageGap",
  gap_daemon: "speed.stageGapDaemon",
  model: "speed.stageModel",
  first_token: "speed.stageFirstToken",
  tool: "speed.stageTool",
};

/** Seconds as the table shows them: one decimal under 100. */
function seconds(value) {
  return value < 100 ? value.toFixed(1) : value.toFixed(0);
}

/** @param {PerfRow} row */
function rowOf(row) {
  return el(
    "tr",
    null,
    el("td", null, row.name),
    el("td", { class: "num" }, String(row.n)),
    el("td", { class: "num" }, seconds(row.p50)),
    el("td", { class: "num" }, seconds(row.p95)),
    el("td", { class: "num" }, seconds(row.p99)),
    el("td", { class: "num" }, seconds(row.max)),
    el("td", { class: row.over_3s > 0 ? "num speed-slow" : "num" }, String(row.over_3s)),
  );
}

/** The rows of one stage as a card with its table. @param {PerfStage} stage @param {PerfRow[]} rows */
function stageCard(stage, rows) {
  const heads = [t("speed.colWhat"), "n", "p50", "p95", "p99", t("speed.colMax"), t("speed.colOver3")];
  const table = el(
    "div",
    { class: "table-scroll" },
    el("table", { class: "table wide speed-table" }, el("thead", null, el("tr", null, heads.map((head) => el("th", null, head)))), el("tbody", null, rows.map(rowOf))),
  );
  return { card: el("section", { class: "card" }, el("div", { class: "card-head" }, el("span", { class: "grow" }, t(STAGE_TITLES[stage]))), table), table };
}

/** The heading of each group of the daily numbers. @type {Record<import("../dailyrules.js").DailyGroup, import("../i18n.js").WordKey>} */
const GROUP_TITLES = {
  faster: "speed.groupFaster",
  smarter: "speed.groupSmarter",
  smoother: "speed.groupSmoother",
  cheaper: "speed.groupCheaper",
};

/** The words of each line of the daily numbers. @type {Record<string, import("../i18n.js").WordKey>} */
const LINE_WORDS = {
  firstText: "speed.lineFirstText",
  firstToken: "speed.lineFirstToken",
  runDone: "speed.lineRunDone",
  gap: "speed.lineGap",
  ready: "speed.lineReady",
  achieved: "speed.lineAchieved",
  stopped: "speed.lineStopped",
  retries: "speed.lineRetries",
  steers: "speed.lineSteers",
  questions: "speed.lineQuestions",
  stalls: "speed.lineStalls",
  toolErrors: "speed.lineToolErrors",
  perDone: "speed.linePerDone",
  cache: "speed.lineCache",
};

const BAR_W = 8;
const BAR_GAP = 3;
const BARS_H = 28;

/** A bar a day, today's last and in the accent; a day with nothing is a short dash. @param {(number | null)[]} series */
function bars(series) {
  const heights = barHeights(series);
  const width = heights.length * (BAR_W + BAR_GAP) - BAR_GAP;
  return svg(
    "svg",
    { class: "daily-bars", viewBox: `0 0 ${width} ${BARS_H}`, width: String(width), height: String(BARS_H), "aria-hidden": "true" },
    ...heights.map((share, index) => {
      const tall = share === null ? 2 : Math.max(2, Math.round(share * BARS_H));
      return svg("rect", {
        class: share === null ? "daily-bar empty" : index === heights.length - 1 ? "daily-bar today" : "daily-bar",
        x: String(index * (BAR_W + BAR_GAP)),
        y: String(BARS_H - tall),
        width: String(BAR_W),
        height: String(tall),
        rx: "1.5",
      });
    }),
  );
}

/** How today stands against yesterday, in words. @param {import("../dailyrules.js").DailyLine} line @param {import("../dailyrules.js").DailyChange} change */
function changeWords(line, change) {
  if (change.now === null) {
    return { text: t("speed.dailyNoToday"), tone: "" };
  }
  if (change.delta === null || change.verdict === null) {
    return { text: "", tone: "" };
  }
  const amount = formatDelta(line.unit, change.delta);
  if (change.verdict === "same" || amount === null) {
    return { text: t("speed.dailySame"), tone: "" };
  }
  return {
    text: t(change.delta < 0 ? "speed.dailyLess" : "speed.dailyMore", { amount }),
    tone: change.verdict === "better" ? "good" : "bad",
  };
}

/** One line: its words, today's value, the change and the bars. @param {import("../dailyrules.js").DailyView} view @param {import("../dailyrules.js").DailyLine} line */
function dailyLine(view, line) {
  const series = seriesOf(view, line);
  const change = changeOf(series, line.better);
  const said = changeWords(line, change);
  const now = change.now === null ? "–" : formatValue(line.unit, change.now);
  return el(
    "div",
    { class: "daily-line", "data-line": line.id },
    el(
      "div",
      { class: "daily-text" },
      el("div", { class: "daily-label" }, t(LINE_WORDS[line.id])),
      el("div", { class: "daily-now" }, el("strong", { class: "daily-value" }, now), said.text === "" ? null : el("span", { class: `daily-change ${said.tone}`.trim() }, said.text)),
    ),
    bars(series),
  );
}

/** The daily numbers' cards, a group each. @param {import("../dailyrules.js").DailyView} view */
function dailyCards(view) {
  return DAILY_GROUPS.map((group) =>
    el(
      "section",
      { class: "card daily-group" },
      el("div", { class: "card-head" }, el("span", { class: "grow" }, t(GROUP_TITLES[group]))),
      el("div", { class: "card-pad daily-lines" }, ...DAILY_LINES.filter((line) => line.group === group).map((line) => dailyLine(view, line))),
    ),
  );
}

export function mount(root) {
  let disposed = false;
  /** @type {Array<() => void>} */
  let cues = [];
  const summary = el("p", { class: "small muted" });
  const body = el("div", { class: "stack" }, inlineLoading());

  function stopCues() {
    for (const stop of cues) {
      stop();
    }
    cues = [];
  }

  async function loadDaily() {
    body.replaceChildren(inlineLoading());
    try {
      /** @type {import("../dailyrules.js").DailyView} */
      const view = await api.get(`/diagnostics/daily?days=${DAILY_DAYS}`);
      if (disposed) {
        return;
      }
      stopCues();
      summary.textContent = t("speed.dailySummary", { count: view.days.length });
      if (!view.rows.some((row) => row.name === "runs" && row.dim === "" && row.day !== view.today)) {
        body.replaceChildren(el("div", { class: "card-pad hint" }, t("speed.dailyEmpty")), ...dailyCards(view));
        return;
      }
      body.replaceChildren(...dailyCards(view));
    } catch (error) {
      if (!disposed) {
        body.replaceChildren(inlineError(error, () => attempt(() => loadDaily())));
      }
    }
  }

  /** The window chosen now, read again. */
  function reload() {
    const chosen = windows.value();
    return chosen === "days" ? loadDaily() : load(chosen === "7d" ? "7d" : "24h");
  }

  /** @param {"24h" | "7d"} window */
  async function load(window) {
    body.replaceChildren(inlineLoading());
    try {
      /** @type {PerfTable} */
      const table = await api.get(`/diagnostics/speed?window=${window}`);
      if (disposed) {
        return;
      }
      stopCues();
      summary.textContent =
        window === "24h" ? tCount(table.runs, "speed.summaryDayOne", "speed.summaryDay") : tCount(table.runs, "speed.summaryWeekOne", "speed.summaryWeek");
      if (table.rows.length === 0) {
        body.replaceChildren(el("div", { class: "card-pad hint" }, t("speed.empty")));
        return;
      }
      /** @type {Map<PerfStage, PerfRow[]>} */
      const stages = new Map();
      for (const row of table.rows) {
        stages.set(row.stage, [...(stages.get(row.stage) ?? []), row]);
      }
      const cards = [...stages].map(([stage, rows]) => stageCard(stage, rows));
      body.replaceChildren(...cards.map((made) => made.card));
      cues = cards.map((made) => scrollCue(made.table));
    } catch (error) {
      if (!disposed) {
        body.replaceChildren(inlineError(error, () => attempt(() => reload())));
      }
    }
  }

  const windows = segmented(
    [
      { id: "24h", label: t("speed.window24h"), hint: "" },
      { id: "7d", label: t("speed.window7d"), hint: "" },
      { id: "days", label: t("speed.windowDays"), hint: "" },
    ],
    "24h",
    () => attempt(() => reload()),
  );
  const refresh = el("button", { class: "btn ghost sm", type: "button", "aria-label": t("speed.refresh"), title: t("speed.refresh"), onclick: () => attempt(() => reload()) }, icon("refresh"), t("speed.refresh"));

  // Under Settings the head is the host's, and nothing is left for the page (a null appended would read "null").
  const head = pageHead(t("speed.title"), t("speed.about"), null);
  root.append(...(head === null ? [] : [head]), el("div", { class: "speed-controls" }, windows.element, refresh), summary, body);
  attempt(() => load("24h"));
  return () => {
    disposed = true;
    stopCues();
  };
}
