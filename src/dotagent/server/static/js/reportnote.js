// A helper's report in the conversation (item 2329): Dot's note, folded, never the owner's message.

import { el } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { prose } from "./prose.js";

/**
 * What opens a run a helper's report started (item 2329): one folded line, "A helper reported back", that opens to the
 * report as the helper wrote it, without the note's words to the model around it. Before, the note stood as the
 * owner's own message.
 */
export function reportNote(goal) {
  const open = goal.indexOf("<delegate_content");
  const start = open === -1 ? -1 : goal.indexOf(">", open);
  const end = start === -1 ? -1 : goal.indexOf("</delegate_content", start);
  const words = (end === -1 ? goal : goal.slice(start + 1, end)).trim();
  const head = el("summary", { class: "report-note-head" }, icon("users"), el("span", null, t("history.helperReported")), el("span", { class: "chev" }, icon("chevron")));
  return el("details", { class: "note background-note report-note" }, head, el("div", { class: "report-note-body" }, prose(words)));
}
