// How often a schedule of a chat asks again, in words (items 281, 580, 590 and 592): the rhythms "/loop" makes (every
// 30 minutes, every 2 hours) and the days and times a schedule a run made keeps (every day at 10:00, on Mon, Wed and
// Fri at 18:30), as the loop line over the composer and the mark of a chat in the sidebar say them, in the interface's
// language (i18n.js). Pure, so that it runs under Node without a page.

import { t, uiLanguage, uiLocale } from "./i18n.js";

// A day alone by its name ("on Mondays at 09:00"), days together by their short names, so that the time after them
// stays in sight on a phone's line (item 592: "on Mondays, Wednesdays and Frid…" lost it).
/** @type {import("./i18n.js").WordKey[]} */
const DAYS = ["rhythm.sundays", "rhythm.mondays", "rhythm.tuesdays", "rhythm.wednesdays", "rhythm.thursdays", "rhythm.fridays", "rhythm.saturdays"];
/** @type {import("./i18n.js").WordKey[]} */
const SHORT_DAYS = ["rhythm.sun", "rhythm.mon", "rhythm.tue", "rhythm.wed", "rhythm.thu", "rhythm.fri", "rhythm.sat"];
const HOUR_MINUTE = new Intl.DateTimeFormat(uiLocale(), { hour: "2-digit", minute: "2-digit", hour12: false });
const WEEKDAY = new Intl.DateTimeFormat(uiLocale(), { weekday: "short" });
const DAY_MONTH = new Intl.DateTimeFormat(uiLocale(), { day: "numeric", month: "short" });
const DAY_KEY = new Intl.DateTimeFormat("en-CA", { year: "numeric", month: "2-digit", day: "2-digit" });
const LONG_WEEKDAY = new Intl.DateTimeFormat(uiLocale(), { weekday: "long" });
const DAY_MONTH_YEAR = new Intl.DateTimeFormat(uiLocale(), { day: "numeric", month: "short", year: "numeric" });
const YEAR = new Intl.DateTimeFormat("en-CA", { year: "numeric" });
// A next firing this far away or more is named by its date: a day's name alone would read as the coming one.
const WEEK_S = 6 * 24 * 3600;
// A firing this little past its time is happening now (the scheduler moves the next one on at its tick); one past it
// longer was missed, while the daemon was off, and is named by its date.
const DUE_GRACE_S = 5 * 60;

/** "a", "a and b", "a, b and c". */
function listed(words) {
  return words.length < 2 ? words.join("") : t("rhythm.listed", { first: words.slice(0, -1).join(", "), last: words.at(-1) });
}

/** The times of a cron's minute and hour fields ("09:00 and 19:00"), or null for a form that names no plain times. */
function cronTimes(minute, hour) {
  if (!/^\d{1,2}$/.test(minute) || !/^\d{1,2}(,\d{1,2})*$/.test(hour)) {
    return null;
  }
  const hours = [...new Set(hour.split(",").map(Number))].sort((a, b) => a - b);
  return listed(hours.map((each) => `${String(each).padStart(2, "0")}:${minute.padStart(2, "0")}`));
}

/** The days of a cron's day-of-week field ("every day", "on weekdays", "on Mondays", "on Mon and Fri"), or null. */
function cronDays(day) {
  if (day === "*") {
    return t("rhythm.everyDay");
  }
  if (day === "1-5") {
    return t("rhythm.weekdays");
  }
  if (/^[0-7](,[0-7])*$/.test(day)) {
    // In the order of a week that starts on Monday, as en-GB's does; 0 and 7 are both Sunday.
    const numbers = [...new Set(day.split(",").map((each) => Number(each) % 7))].sort((a, b) => ((a + 6) % 7) - ((b + 6) % 7));
    if (numbers.length === 2 && numbers.includes(0) && numbers.includes(6)) {
      return t("rhythm.weekends");
    }
    return numbers.length === 1 ? t("rhythm.onDay", { day: t(DAYS[numbers[0]]) }) : t("rhythm.onDay", { day: listed(numbers.map((each) => t(SHORT_DAYS[each]))) });
  }
  return null;
}

/** How often a schedule of the rhythm `cron` asks again, in words: "every 30 minutes", "every hour", "every 2 hours",
 * "every day at 10:00", "on weekdays at 09:00", "on Mondays at 09:00", "on Mon, Wed and Fri at 18:30"; null for another
 * form (a day of the month, a month, a range of minutes). */
export function loopRhythm(cron) {
  const minutes = /^\*\/(\d+) \* \* \* \*$/.exec(cron);
  if (minutes !== null) {
    return t("rhythm.minutes", { count: minutes[1] });
  }
  if (cron === "0 * * * *") {
    return t("rhythm.hour");
  }
  const hours = /^0 \*\/(\d+) \* \* \*$/.exec(cron);
  if (hours !== null) {
    return t("rhythm.hours", { count: hours[1] });
  }
  const fields = cron.trim().split(/\s+/);
  if (fields.length !== 5 || fields[2] !== "*" || fields[3] !== "*") {
    return null;
  }
  const times = cronTimes(fields[0], fields[1]);
  const days = cronDays(fields[4]);
  return times === null || days === null ? null : t("rhythm.daysAt", { days, times });
}

/** When a schedule fires next (`at`, seconds), as the sidebar says it: the time alone later today ("15:30"), the day's
 * name and the time within the coming week ("Fri 18:30"), else the date and the time ("1 Nov 09:00"), so that a firing
 * weeks away, or one missed while the daemon was off, does not read as the coming one; one a few minutes past its time
 * is the one happening now, said as today's. `now` is in seconds too. */
export function nextFiring(at, now) {
  const when = new Date(at * 1000);
  const time = HOUR_MINUTE.format(when);
  if (at < now - DUE_GRACE_S || at - now >= WEEK_S) {
    return `${DAY_MONTH.format(when)} ${time}`;
  }
  // One happening now is said by its time alone, also when it fell a moment before midnight.
  if (at <= now) {
    return time;
  }
  return DAY_KEY.format(when) === DAY_KEY.format(new Date(now * 1000)) ? time : `${WEEKDAY.format(when)} ${time}`;
}

/** When a schedule last ran (`at`, seconds, in the past), as the sidebar says a moment gone by: the time alone when it
 * was today ("09:00"), else the date and the time ("21 Nov 09:00"). `now` is in seconds too. */
export function lastMoment(at, now) {
  const when = new Date(at * 1000);
  const time = HOUR_MINUTE.format(when);
  return DAY_KEY.format(when) === DAY_KEY.format(new Date(now * 1000)) ? time : `${DAY_MONTH.format(when)} ${time}`;
}

// A moment as the daemon writes it for the owner's list of schedules (item 778): "Mon 2026-12-07 03:43".
const STAMP = /^[A-Z][a-z]{2}(?= (\d{4})-(\d{2})-(\d{2}) )/;

/** A moment the daemon wrote ("Mon 2026-12-07 03:43") with its weekday in the interface's language ("Pzt 2026-12-07
 * 03:43"); English keeps it as it is written, and text that is no such moment is returned as it is. */
export function stampWords(stamp) {
  const found = uiLanguage() === "en" ? null : STAMP.exec(stamp);
  if (found === null) {
    return stamp;
  }
  const day = new Date(Date.UTC(Number(found[1]), Number(found[2]) - 1, Number(found[3])));
  return `${new Intl.DateTimeFormat(uiLocale(), { weekday: "short", timeZone: "UTC" }).format(day)}${stamp.slice(3)}`;
}

/** When a schedule that runs once runs (`at`, seconds), in few words (items 1178 and 1179), from `now` (seconds too):
 * "today at 18:53", "tomorrow at 10:00", "Saturday at 09:00" within the coming week, else "17 Nov at 10:00", with the
 * year when it is not this one. */
export function onceAt(at, now) {
  const when = new Date(at * 1000);
  const time = HOUR_MINUTE.format(when);
  const day = DAY_KEY.format(when);
  const today = new Date(now * 1000);
  // Tomorrow by the calendar, not 24 hours on: a day a clock change shortens or lengthens is a day still.
  const tomorrow = new Date(today.getFullYear(), today.getMonth(), today.getDate() + 1);
  const date =
    day === DAY_KEY.format(today)
      ? t("rhythm.today")
      : day === DAY_KEY.format(tomorrow)
        ? t("rhythm.tomorrow")
        : at > now && at - now < WEEK_S
          ? LONG_WEEKDAY.format(when)
          : YEAR.format(when) === YEAR.format(new Date(now * 1000))
            ? DAY_MONTH.format(when)
            : DAY_MONTH_YEAR.format(when);
  return t("rhythm.onceAt", { date, time });
}

// How often a taught task can repeat, as the cron's day-of-week field says it (a week's day is chosen beside it).
export const REPEAT_RHYTHMS = [
  { id: "day", label: t("rhythm.everyDay2"), days: "*" },
  { id: "weekdays", label: t("rhythm.onWeekdays"), days: "1-5" },
  { id: "week", label: t("rhythm.everyWeek"), days: null },
];
// The days of a week, Monday first, by the cron's numbers.
export const WEEK_DAYS = [
  ["1", t("rhythm.monday")],
  ["2", t("rhythm.tuesday")],
  ["3", t("rhythm.wednesday")],
  ["4", t("rhythm.thursday")],
  ["5", t("rhythm.friday")],
  ["6", t("rhythm.saturday")],
  ["0", t("rhythm.sunday")],
];

/** The cron of a taught task's repeat (item 666): a rhythm (`REPEAT_RHYTHMS`' id), a day of the week ("1" for Monday) and a time ("09:30"). */
export function repeatCron(rhythm, day, time) {
  const [hour, minute] = time.split(":").map(Number);
  const days = REPEAT_RHYTHMS.find((each) => each.id === rhythm)?.days ?? day;
  return `${minute} ${hour} * * ${days}`;
}
