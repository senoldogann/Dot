// A helper's report in the conversation (item 2329), and a work order that came back to the run that gave it (item 2451):
// Dot's note, folded, never the owner's message.

import { actorFace, DOT_ID } from "./actors.js";
import { clip, el } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { prose } from "./prose.js";
import { workReportHead } from "./workreport.js";

/**
 * A helper's report in the conversation (item 2329, with its author from item 2899): one folded line, "A helper reported
 * back" (or "Scout reported back" when a bot's reply is the report), that opens to the report as the helper wrote it,
 * drawn with the chat's Markdown, without the note's words to the model around it. Before item 2329 the note stood as the
 * owner's own message.
 * @param {import("./helperreport.js").HelperReport} reported
 */
export function reportNote(reported) {
  const title = reported.agentName === null ? t("history.helperReported") : t("history.nameReported", { name: reported.agentName });
  const head = el("summary", { class: "report-note-head" }, icon("users"), el("span", null, title), el("span", { class: "chev" }, icon("chevron")));
  return el("details", { class: "note background-note report-note" }, head, el("div", { class: "report-note-body" }, prose(reported.report)));
}

/**
 * Whether `reported` is a member's reply in a group chat that a page draws as the member's own message (item 2912): a
 * group chat's bot, named, with its id for its face.
 * @param {import("./helperreport.js").HelperReport} reported
 */
export function isMemberMessage(reported) {
  return reported.group && reported.agentId !== null && reported.agentName !== null;
}

/**
 * A member's late reply in a group chat (item 2912), as its own message: the bot's face and name over its words, drawn
 * with the chat's Markdown and file chips as a bot's answer is, where before a grey folded line, "A helper reported
 * back", stood. Dot's next words wear Dot's face after it, as after anyone else's.
 * @param {import("./helperreport.js").HelperReport} reported a report `isMemberMessage` says is a member's
 */
export function memberMessage(reported) {
  const name = reported.agentName ?? "";
  return el(
    "article",
    { class: "answer member-message", "aria-label": name },
    el("span", { class: "turn-face" }, actorFace(reported.agentId ?? DOT_ID, "idle", null)),
    el("div", { class: "member-name" }, name),
    prose(reported.report),
  );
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
