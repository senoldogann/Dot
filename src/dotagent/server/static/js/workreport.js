// A work order that came back to the run that gave it (item 2451): what its steer event carries and the words of its folded
// line, the phone's `workReportHead`. Pure, so it runs under Node.

import { clip } from "./dom.js";
import { t } from "./i18n.js";

/** The `source` of a steer event that tells the lead a work order came back (the daemon's `agent/work_report.py`). */
const WORK_REPORT_SOURCE = "work_report";
// The order's title on the folded line: long enough to know it, short enough for one or two lines on a phone.
const TITLE_CHARS = 90;

/**
 * @typedef {object} WorkReport
 * @property {string} orderTitle the order's title
 * @property {string} agent the agent that worked on it
 * @property {string | null} agentId that agent's id, whose face the row wears (item 2760); null for a report written
 * before the field
 * @property {string} endedAs how its attempt ended: `done`, `failed`, `cancelled`, `handed_back`, or `stuck`
 * @property {string} report the agent's own words, or why it waits when stuck; never fenced
 * @property {boolean} tainted whether third parties could author them (drawn as the chat draws any answer, item 2760)
 * @property {string | null} attemptRunId the attempt's run whose end it tells (item 2588); null for a stuck order's
 * report and one written before the field
 */

/**
 * The work order a steer event's data carries; null for any other steer, and for a note written before the fields,
 * which is drawn as it always was.
 * @param {Record<string, unknown>} data
 * @returns {WorkReport | null}
 */
export function workReportOf(data) {
  const { source, order_title: orderTitle, agent, agent_id: agentId, ended_as: endedAs, report, tainted, attempt_run_id: attempt } = data;
  if (source !== WORK_REPORT_SOURCE) {
    return null;
  }
  if (typeof orderTitle !== "string" || typeof agent !== "string" || typeof endedAs !== "string" || typeof report !== "string" || typeof tainted !== "boolean") {
    return null;
  }
  return {
    orderTitle,
    agent,
    agentId: typeof agentId === "string" ? agentId : null,
    endedAs,
    report,
    tainted,
    attemptRunId: typeof attempt === "string" ? attempt : null,
  };
}

/**
 * "Research Desk finished: How a local voice session… · waits for review": the agent, the order's title and how its
 * attempt ended, then that it waits for the lead's review.
 * @param {WorkReport} report
 */
export function workReportHead(report) {
  const words = { agent: report.agent, title: clip(report.orderTitle, TITLE_CHARS) };
  const ended =
    report.endedAs === "done"
      ? t("workReport.finished", words)
      : report.endedAs === "failed"
        ? t("workReport.failed", words)
        : report.endedAs === "cancelled"
          ? t("workReport.stopped", words)
          : report.endedAs === "handed_back"
            ? t("workReport.handedBack", words)
            : t("workReport.stuck", words);
  return t("workReport.waits", { ended });
}
