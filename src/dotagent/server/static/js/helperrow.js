// The one helper row (owner 2026-11-28, after the iPhone's group of helpers in a chat): the conversation's helper rows,
// the side panel's Lineage says a helper the same way. Who works on it (owner 2026-12-07, item 2760): the face of the
// bot at work with a ring in the colour of how it stands, its name (a bot's, or "Helper" for a plain helper) and
// "· Working" in that colour, its time and a chevron on the first line; the job in the quiet ink under them; where the
// place shows it, what it does now as a quiet third line. No provider, model or level: those are the run's page's.
// DotNext draws the same row (`HelperRowView`).

import { actorFace } from "./actors.js";
import { el, setText } from "./dom.js";
import { faceState } from "./face.js";
import { stateWord } from "./helpercard.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";

/**
 * Who works on a helper as its row names it (item 2760): the bot's name the daemon sent (`agent_name`), else the role
 * word of a plain helper. Never the provider or the model.
 * @param {string | null | undefined} agentName
 */
export function workerName(agentName) {
  return typeof agentName === "string" && agentName !== "" ? agentName : t("helperrow.helper");
}

/**
 * One helper row as a link to its page: `{ href, actor, name, job, status, doing, age }` (`actor` the id of the face it
 * wears, the bot's or the run's own; `name` from `workerName`; `job` its title; `doing` the words of its third line, null
 * for none; `age` its time in words). Returns `{ node, paint(status, age) }`; `paint` writes how it stands and its time
 * again, and only what changed. `rowClass` names the place's own class of the row.
 * @param {{ rowClass: string, href: string, actor: string, name: string, job: string, hint: string, status: string, doing: string | null, age: string }} parts
 */
export function helperRow({ rowClass, href, actor, name, job, hint, status, doing, age }) {
  const ring = el("span", { class: `status-ring s-${status}`, role: "img", "aria-label": stateWord(status) });
  const word = el("span", { class: `helper-word s-${status}` }, stateWord(status));
  const time = el("span", { class: "lineage-age" }, age);
  const node = el(
    "a",
    { class: `${rowClass} helper-row`, href, title: hint },
    el("span", { class: "child-face helper-face" }, actorFace(actor, faceState(status), null), ring),
    el(
      "span",
      { class: "helper-main" },
      el("span", { class: "helper-head" }, el("span", { class: "lineage-title helper-name" }, name), word),
      job === "" ? null : el("span", { class: "helper-job" }, job),
      doing === null || doing === "" ? null : el("span", { class: "helper-doing" }, doing),
    ),
    time,
    el("span", { class: "chev" }, icon("chevron")),
  );
  let drawn = status;

  /** How the helper stands at the tick, and its time. */
  function paint(next, nextAge) {
    setText(time, nextAge);
    if (next === drawn) {
      return;
    }
    drawn = next;
    ring.className = `status-ring s-${next}`;
    ring.setAttribute("aria-label", stateWord(next));
    word.className = `helper-word s-${next}`;
    setText(word, stateWord(next));
  }

  return { node, paint };
}
