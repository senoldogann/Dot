// The routine agenda (item 2859), in Settings › Scheduled tasks under the standing orders: the next runs of every enabled
// schedule over the coming seven days, grouped by day. It is read from `GET /api/standing-orders/agenda`, whose times are
// those the scheduler fires at, and changes nothing. Each run says it is scheduled, its bot and its time, marks what may
// stop it from starting (the sources it watches, your check, the Mac asleep) and the other schedules whose run falls
// within a few minutes of it.

import { api } from "./api.js";
import { el, joined } from "./dom.js";
import { listAnd, t, tCount, uiLocale } from "./i18n.js";
import { errorPanel, loadingPanel, setCard, setRow, setSection } from "./panels.js";
import { attempt } from "./ui.js";

const HOUR_S = 3600;

/** "Friday 15 January": a day the daemon named as `YYYY-MM-DD` in its own zone, read as that date wherever the page is. */
function dayWords(date) {
  return new Intl.DateTimeFormat(uiLocale(), { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" }).format(new Date(`${date}T12:00:00Z`));
}

/** How long a firing missed while the Mac slept may still start, in words: "6 hours". */
function windowWords(seconds) {
  const hours = Math.round(seconds / HOUR_S);
  return hours >= 1 ? tCount(hours, "agenda.countHour", "agenda.countHours") : tCount(Math.max(1, Math.round(seconds / 60)), "agenda.countMinute", "agenda.countMinutes");
}

/** The mark of one thing that may stop a run starting, with what it means as its hover text. */
function caution(kind, agenda) {
  const marks = {
    watch: [t("agenda.cautionWatch"), t("agenda.cautionWatchTitle")],
    check: [t("agenda.cautionCheck"), t("agenda.cautionCheckTitle")],
    asleep: [t("agenda.cautionAsleep"), t("agenda.cautionAsleepTitle", { window: windowWords(agenda.catch_up_s) })],
  };
  const [label, title] = marks[kind];
  return el("span", { class: "badge b-warn", title }, label);
}

function runRow(run, agenda) {
  const overlap =
    run.overlaps.length === 0
      ? null
      : el(
          "span",
          { class: "badge b-warn", title: t("agenda.overlapTitle", { minutes: Math.round(agenda.overlap_s / 60) }) },
          t("agenda.overlaps", { names: listAnd(run.overlaps) }),
        );
  return setRow({
    title: el(
      "span",
      { class: "sched-title" },
      el("span", { class: "row-title" }, run.name),
      el("span", { class: "badge b-info" }, t("agenda.scheduled")),
    ),
    lead: el(
      "div",
      { class: "row-meta when-line" },
      ...joined([
        el("span", { class: "nowrap" }, run.time),
        el("span", null, run.bot === null ? t("agenda.byDot") : t("agenda.byBot", { bot: run.bot })),
        ...run.cautions.map((kind) => caution(kind, agenda)),
        overlap,
      ]),
    ),
  });
}

function dayBlock(day, agenda) {
  return el(
    "div",
    { class: "set-day", dataset: { agendaDay: day.date } },
    el("h3", { class: "set-section-title" }, dayWords(day.date)),
    setCard(...day.runs.map((run) => runRow(run, agenda))),
  );
}

/** What the page says once, under the days: whether Dot keeps the Mac awake, and what an asleep Mac does to a run. */
function footnote(agenda) {
  const window = windowWords(agenda.catch_up_s);
  return el("p", { class: "set-section-lead" }, t(agenda.held_awake ? "agenda.noteHeld" : "agenda.noteNotHeld", { window }));
}

/** The section, for the page that holds the standing orders. Returns the element, `reload()` and `dispose()`. */
export function mountAgenda() {
  let disposed = false;
  let ticket = 0;
  let agenda = null;
  const holder = el("div", { class: "set-sections", dataset: { agenda: "" } }, loadingPanel());

  function paint() {
    const runs = agenda.days.reduce((total, day) => total + day.runs.length, 0);
    holder.replaceChildren(
      setSection({
        title: t("agenda.title"),
        lead: runs === 0 ? t("agenda.empty") : `${tCount(runs, "agenda.countRun", "agenda.countRuns")} · ${t("agenda.lead", { zone: agenda.zone })}`,
        body:
          runs === 0
            ? []
            : el(
                "div",
                { class: "set-days" },
                ...agenda.days.map((day) => dayBlock(day, agenda)),
                agenda.more.length === 0 ? null : el("p", { class: "set-section-lead" }, t("agenda.more", { names: listAnd(agenda.more) })),
                footnote(agenda),
              ),
      }),
    );
  }

  async function reload() {
    const mine = ++ticket;
    try {
      const fresh = await api.get("/standing-orders/agenda");
      if (disposed || mine !== ticket) {
        return;
      }
      agenda = fresh;
      paint();
    } catch (error) {
      if (disposed || mine !== ticket) {
        return;
      }
      if (agenda === null) {
        holder.replaceChildren(errorPanel(error, () => attempt(reload)));
      } else {
        console.warn("the agenda could not be read again", error);
      }
    }
  }

  return {
    element: holder,
    reload,
    dispose() {
      disposed = true;
    },
  };
}
