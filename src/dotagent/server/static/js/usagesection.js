// What the tasks used in the last week, as a section of Settings › Models (item 1403): the windows of the Claude plan the
// tasks last saw, the whole week in a line and a row for each day with a bar of its tokens, from `GET /api/usage`; the
// tasks that used the most. It shows time, the words the models read and wrote, how full the plan is, and an estimate
// in dollars from a public price list (item 1856). Words in usagewords.js.

import { api, query } from "./api.js";
import { el } from "./dom.js";
import { inlineError, inlineLoading, setCard, setRow, setSection } from "./panels.js";
import {
  barShare,
  dayLabel,
  dayLine,
  localDay,
  resultsLine,
  topRunLine,
  totalLine,
  windowLine,
  windowName,
  windowShare,
} from "./usagewords.js";
import { t } from "./i18n.js";

const DAYS = 7;
const LEAD = t("usagesection.whatYourTasksUsedIn", { DAYS });

/** A thin bar `share` percent full. */
function bar(share) {
  const fill = el("span", { class: "usage-bar-fill" });
  fill.style.setProperty("--share", `${share}%`);
  return el("div", { class: "usage-bar", "aria-hidden": "true" }, fill);
}

/** A window of the plan the tasks last saw: its name, how full it was and when it resets, with a bar when the plan said. */
function windowRow(window, now) {
  const share = windowShare(window);
  const row = setRow({ title: t("usagesection.claudePlanWindowname", { windowName: windowName(window.kind) }), lead: windowLine(window, now), body: share === null ? null : bar(share) });
  row.dataset.usageWindow = window.kind;
  return row;
}

/** A day: its name, what the tasks started on it used, and a bar of its tokens against the busiest day. */
function dayRow(day, days, today) {
  const row = setRow({ title: dayLabel(day.day, today), lead: dayLine(day), body: bar(barShare(day, days)) });
  row.dataset.usageDay = day.day;
  return row;
}

/** One of the tasks that used the most: the start of its goal, and its source, model, steps and tokens; it opens the task. */
function topRow(run) {
  const link = el("a", { href: `#/runs/${encodeURIComponent(run.run_id)}`, class: "usage-top-goal" }, run.goal === "" ? t("usagesection.untitledTask") : run.goal);
  const row = setRow({ title: link, lead: topRunLine(run) });
  row.dataset.usageTop = run.run_id;
  return row;
}

/**
 * The Usage section: `{ element, load() }`. `load()` reads the usage and draws it (the card says "Loading" until then,
 * and a failure with a way to try again); it never throws, so a page that fails to read it keeps its other sections.
 * The owning view aborts `signal` when it leaves to cancel the reads.
 * @param {AbortSignal} signal
 */
export function buildUsage(signal) {
  const card = setCard(inlineLoading());
  const top = setCard();
  const used = setSection({ title: t("usagesection.usage"), lead: LEAD, body: card });
  used.dataset.section = "usage";
  const costliest = setSection({ title: t("usagesection.tasksThatUsedTheMost"), lead: t("usagesection.theDaysDaysCostliestTasks", { DAYS }), body: top });
  costliest.dataset.section = "usage-top";
  const element = el("div", { class: "set-sections" }, used, costliest);

  function paint(usage) {
    const now = Date.now() / 1000;
    const today = localDay(now);
    // The newest day first: what happened today is what the owner looks for.
    const days = [...usage.days].reverse();
    const total = setRow({ title: t("usagesection.lastDaysDays", { DAYS }), lead: totalLine(usage.days) });
    total.dataset.usageTotal = "";
    // What the week's tasks came to beside what they cost (item 2139): the cost of a verified result, and the quiet runs.
    const results =
      usage.results === null || usage.results === undefined
        ? null
        : setRow({ title: t("usagewords.resultsTitle"), lead: resultsLine(usage.results) });
    if (results !== null) {
      results.title = t("usagewords.resultsLead");
      results.dataset.usageResults = "";
    }
    card.replaceChildren(...usage.windows.map((window) => windowRow(window, now)), total, results, ...days.map((day) => dayRow(day, usage.days, today)));
    top.replaceChildren(...(usage.top_runs.length === 0 ? [setRow({ title: t("usagesection.noTasksYet") })] : usage.top_runs.map(topRow)));
  }

  async function load() {
    try {
      const usage = await api.get(`/usage${query({ days: DAYS })}`, { signal });
      if (signal.aborted) {
        return;
      }
      paint(usage);
    } catch (error) {
      if (signal.aborted) {
        return;
      }
      card.replaceChildren(
        inlineError(error, () => {
          card.replaceChildren(inlineLoading());
          load();
        }),
      );
    }
  }

  return { element, load };
}
