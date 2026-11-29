// The one helper row (owner 2026-11-28, after the iPhone's group of helpers in a chat): the conversation's helper rows,
// the Task tab's Lineage and the Agents tab say a helper the same way. A dot in the colour of how it stands, its title
// and "· Working" in that colour, its time and a chevron on the first line; its provider's mark and "OpenCode Go ·
// DeepSeek V4.1 Flash · High" in the quiet ink under them; where the place shows it, what it does now as a quiet third
// line. DotNext draws the same row (`HelperRowView`).

import { el, setText } from "./dom.js";
import { stateWord } from "./helpercard.js";
import { engineWords } from "./helperwords.js";
import { icon } from "./icons.js";
import { providerMark, providerOf } from "./providers.js";

/**
 * The engine line of a helper: its provider's mark and `engineWords`; null for a helper whose model the page does not
 * know yet.
 * @param {string | null} model
 * @param {string | null} effort
 */
export function engineLine(model, effort) {
  if (model === null) {
    return null;
  }
  return el(
    "span",
    { class: "helper-engine" },
    providerMark(providerOf(model)),
    el("span", { class: "helper-engine-words" }, engineWords(model, effort)),
  );
}

/**
 * One helper row as a link to its page: `{ href, title, status, model, effort, doing, age }` (`doing` the words of its
 * third line, null for none; `age` its time in words). Returns `{ node, paint(status, age) }`; `paint` writes how it
 * stands and its time again, and only what changed. `rowClass` names the place's own class of the row.
 * @param {{ rowClass: string, href: string, title: string, hint: string, status: string, model: string | null, effort: string | null, doing: string | null, age: string }} parts
 */
export function helperRow({ rowClass, href, title, hint, status, model, effort, doing, age }) {
  const dot = el("span", { class: `lineage-dot s-${status}`, role: "img", "aria-label": stateWord(status) });
  const word = el("span", { class: `helper-word s-${status}` }, stateWord(status));
  const time = el("span", { class: "lineage-age" }, age);
  const node = el(
    "a",
    { class: `${rowClass} helper-row`, href, title: hint },
    dot,
    el(
      "span",
      { class: "helper-main" },
      el("span", { class: "helper-head" }, el("span", { class: "lineage-title" }, title), word),
      engineLine(model, effort),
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
    dot.className = `lineage-dot s-${next}`;
    dot.setAttribute("aria-label", stateWord(next));
    word.className = `helper-word s-${next}`;
    setText(word, stateWord(next));
  }

  return { node, paint };
}
