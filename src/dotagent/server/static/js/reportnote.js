// A helper's report in the conversation (item 2329), and a work order that came back to the run that gave it (item 2451):
// Dot's note, folded, never the owner's message.

import { actorFace, DOT_ID } from "./actors.js";
import { clip, el } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { prose } from "./prose.js";
import { workReportHead } from "./workreport.js";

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

/**
 * A work order that came back to the run that gave it (item 2451): one folded line, "Research Desk finished: … · waits
 * for review", that opens to the agent's own words, without the note's words to the model nor its fence. The line is
 * laid out as the chat's other cards (item 2760): the face of the bot that worked on it (Dot's for a report written
 * before the bot's id was kept), the line on one line cut with an ellipsis (whole in its title), and the chevron. The
 * words are drawn with the chat's Markdown, as the bot's answer in its own chat is (prose.js puts everything in as
 * text, and makes only http(s) links into anchors).
 * @param {import("./workreport.js").WorkReport} report
 */
export function workReportNote(report) {
  const words = workReportHead(report);
  const face = el("span", { class: "report-note-face", "aria-hidden": "true" }, actorFace(report.agentId ?? DOT_ID, "idle", null));
  const head = el("summary", { class: "report-note-head work-report-head" }, face, el("span", { class: "report-note-title", title: words }, words), el("span", { class: "chev" }, icon("chevron")));
  return el("details", { class: "note background-note report-note work-report" }, head, el("div", { class: "report-note-body" }, prose(report.report)));
}

/**
 * A task's result handed to this chat (item 2759): Dot's line, "A task's result reached this chat: “<task>” with <who>:
 * <its start>", never the owner's message. `data` is its `steer` event's; `text`, the note's words, stands in for an
 * event with no `shown`.
 * @param {Record<string, unknown>} data
 * @param {string} text
 */
export function taskResultLine(data, text) {
  const shown = typeof data.shown === "string" ? data.shown : text;
  return el("div", { class: "note", "data-task-result": "" }, icon("layers"), el("span", null, t("timeline.taskResult", { shown: clip(shown, 400) })));
}
