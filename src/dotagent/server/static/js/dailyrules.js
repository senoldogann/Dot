// The daily numbers of Settings › Maintenance › Speed (item 2305), as the page draws them: which of the daemon's rows
// (dotagent/store/daily.py) each line shows, its series over the days asked for, today's value and how it moved since
// yesterday. Pure but for the interface's language: the phone's DailyNumbers.swift holds the same list and rules.

import { t, uiLocale } from "./i18n.js";

/** @typedef {{ day: string, name: string, dim: string, value: number, n: number }} DailyRow */
/** @typedef {{ days: string[], today: string, rows: DailyRow[] }} DailyView */
/** @typedef {"seconds" | "share" | "count" | "rate" | "amount"} DailyUnit */
/** @typedef {"faster" | "smarter" | "smoother" | "cheaper"} DailyGroup */
/**
 * One line of the page: the row it reads (`name`, `dim`), how its value reads (`unit`; a rate is the row's value over
 * its `n`), which way is better, and its group.
 * @typedef {{ id: string, group: DailyGroup, name: string, dim: string, unit: DailyUnit, better: "lower" | "higher" }} DailyLine
 */
/** @typedef {{ now: number | null, before: number | null, delta: number | null, verdict: "better" | "worse" | "same" | null }} DailyChange */

/** The lines, in the order the page shows them. */
export const DAILY_LINES = /** @type {readonly DailyLine[]} */ ([
  { id: "firstText", group: "faster", name: "first_text_p50", dim: "", unit: "seconds", better: "lower" },
  { id: "firstToken", group: "faster", name: "first_token_p50", dim: "", unit: "seconds", better: "lower" },
  { id: "runDone", group: "faster", name: "run_done_p50", dim: "", unit: "seconds", better: "lower" },
  { id: "gap", group: "faster", name: "gap_daemon_p95", dim: "", unit: "seconds", better: "lower" },
  { id: "ready", group: "faster", name: "daemon_ready_max", dim: "", unit: "seconds", better: "lower" },
  { id: "achieved", group: "smarter", name: "achieved_share", dim: "", unit: "share", better: "higher" },
  { id: "stopped", group: "smarter", name: "ending", dim: "stopped", unit: "count", better: "lower" },
  { id: "retries", group: "smarter", name: "retries", dim: "", unit: "count", better: "lower" },
  { id: "steers", group: "smarter", name: "steers", dim: "", unit: "count", better: "lower" },
  { id: "questions", group: "smarter", name: "questions", dim: "", unit: "count", better: "lower" },
  { id: "stalls", group: "smoother", name: "stalls", dim: "", unit: "count", better: "lower" },
  { id: "toolErrors", group: "smoother", name: "tool_errors", dim: "", unit: "rate", better: "lower" },
  { id: "perDone", group: "cheaper", name: "tokens_per_done", dim: "", unit: "amount", better: "lower" },
  { id: "cache", group: "cheaper", name: "cache_share", dim: "", unit: "share", better: "higher" },
]);

/** The groups, in the order the page shows them. */
export const DAILY_GROUPS = /** @type {readonly DailyGroup[]} */ (["faster", "smarter", "smoother", "cheaper"]);

/** How many days the page asks for. */
export const DAILY_DAYS = 14;

/**
 * The value of `line` on each of the view's days, oldest first: `null` for a day with no sample of it. A count a day
 * that was read has no row of is 0 (the daemon writes no row of an ending none had); a day that was not read is `null`.
 * @param {DailyView} view
 * @param {DailyLine} line
 * @returns {(number | null)[]}
 */
export function seriesOf(view, line) {
  /** @type {Map<string, DailyRow>} */
  const found = new Map();
  /** @type {Set<string>} */
  const read = new Set();
  for (const row of view.rows) {
    if (row.name === "runs" && row.dim === "") {
      read.add(row.day);
    }
    if (row.name === line.name && row.dim === line.dim) {
      found.set(row.day, row);
    }
  }
  return view.days.map((day) => {
    const row = found.get(day);
    if (row === undefined) {
      return line.unit === "count" && read.has(day) ? 0 : null;
    }
    if (line.unit === "rate") {
      return row.n > 0 ? row.value / row.n : null;
    }
    return row.value;
  });
}

/**
 * Today's value (the series' last), yesterday's and how today stands against it, for a line that is `better` lower or
 * higher; a value missing on either day leaves the change unknown.
 * @param {(number | null)[]} series
 * @param {"lower" | "higher"} better
 * @returns {DailyChange}
 */
export function changeOf(series, better) {
  const now = series.length > 0 ? series[series.length - 1] : null;
  const before = series.length > 1 ? series[series.length - 2] : null;
  if (now === null || before === null) {
    return { now, before, delta: null, verdict: null };
  }
  const delta = now - before;
  if (Math.abs(delta) < 1e-9) {
    return { now, before, delta: 0, verdict: "same" };
  }
  const lower = delta < 0;
  return { now, before, delta, verdict: lower === (better === "lower") ? "better" : "worse" };
}

/**
 * A value as the page writes it: seconds with one decimal under a minute and in minutes above; a share or a rate in
 * whole percent; a count as it is; an amount in thousands or millions, each in the interface's language.
 * @param {DailyUnit} unit
 * @param {number} value
 * @returns {string}
 */
export function formatValue(unit, value) {
  const number = (/** @type {number} */ figure, /** @type {number} */ digits) =>
    figure.toLocaleString(uiLocale(), { maximumFractionDigits: digits, minimumFractionDigits: 0 });
  if (unit === "seconds") {
    return value < 60 ? t("speed.unitSeconds", { value: number(value, 1) }) : t("speed.unitMinutes", { value: number(value / 60, 1) });
  }
  if (unit === "share" || unit === "rate") {
    return t("speed.unitPercent", { value: number(value * 100, 0) });
  }
  if (unit === "amount") {
    if (value >= 1e6) {
      return t("speed.unitMillions", { value: number(value / 1e6, 1) });
    }
    return value >= 1e3 ? t("speed.unitThousands", { value: number(value / 1e3, 0) }) : number(value, 0);
  }
  return number(value, 0);
}

/**
 * How much a line moved, as the page writes it, with no sign: a share or a rate in percentage points, else as its
 * value is written. `null` when it is too little to show (it would read 0).
 * @param {DailyUnit} unit
 * @param {number} delta
 * @returns {string | null}
 */
export function formatDelta(unit, delta) {
  const size = Math.abs(delta);
  if (unit === "share" || unit === "rate") {
    const points = Math.round(size * 100);
    return points === 0 ? null : t(points === 1 ? "speed.unitPoint" : "speed.unitPoints", { value: points.toLocaleString(uiLocale()) });
  }
  const written = formatValue(unit, size);
  return written === formatValue(unit, 0) ? null : written;
}

/**
 * The bars of a series: each value as a share of the largest (0 to 1), `null` kept for a day with none.
 * @param {(number | null)[]} series
 * @returns {(number | null)[]}
 */
export function barHeights(series) {
  const top = Math.max(0, ...series.map((value) => value ?? 0));
  return series.map((value) => (value === null ? null : top > 0 ? value / top : 0));
}
