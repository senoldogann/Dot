// A helper's report that came back after the run that started it went on without it (item 2899): what its steer event
// carries, and, for an event written before the fields, the report found in the note's words to the model. Pure, so it
// runs under Node. The phone's `HelperReport` and `helperReportWords` do the same.

/** The `source` of the steer event that brings a helper's report to the run at work in its chat (`helper_reports.py`). */
const HELPER_REPORT_SOURCE = "helper_report";

/**
 * @typedef {object} HelperReport
 * @property {string} report the helper's own words, never the note's words to the model around them
 * @property {string | null} agentId the bot's id when the report is a bot's reply to a message, else null
 * @property {string | null} agentName that bot's name, else null
 * @property {boolean} group whether it is a member's reply in a group chat (item 2912): drawn as the member's own message
 * there, as a folded line anywhere else; false for a report written before the field
 */

/**
 * The report a steer event's data carries; null for any other steer, and for a report written before the fields, which
 * `reportWords` reads from the note.
 * @param {Record<string, unknown>} data
 * @returns {HelperReport | null}
 */
export function helperReportOf(data) {
  const { source, report, agent_id: agentId, agent_name: agentName } = data;
  if (source !== HELPER_REPORT_SOURCE || typeof report !== "string") {
    return null;
  }
  return {
    report,
    agentId: typeof agentId === "string" ? agentId : null,
    agentName: typeof agentName === "string" && agentName !== "" ? agentName : null,
    group: data.group === true,
  };
}

// The head of a run's end as a note gives it: a bot's reply ("Scout (run run_1) ended as done after 3 steps."), a helper's
// ("Delegated run run_1 on model ended as done after 3 steps.").
const HEAD = /^(?:Delegated run \S+ on \S+|.+? \(run \S+\)) ended as .+? after \d+ steps\.\n/m;
// What a note adds after the report: the plan step it leaves open, what the lead is told of the other agents, the
// missing Verification section.
const TRAILERS = [
  /\nIt was started for plan step \d+, which stays as it is:[^\n]*$/,
  /\n(?:Still working in this chat:|No other agent works in this chat now:)[^\n]*$/,
  /\nNo Verification section was reported;[^\n]*$/,
];
const FENCES = ["agent_reply", "delegate_content"];

/** What stands between the marks of the first fence the text opens (`<tag nonce=… run=…>` … `</tag nonce=…>`), or null. */
function fenced(text) {
  const opened = FENCES.map((tag) => ({ tag, open: text.indexOf(`<${tag}`) }))
    .filter((found) => found.open !== -1)
    .sort((a, b) => a.open - b.open)[0];
  if (opened === undefined) {
    return null;
  }
  const start = text.indexOf(">", opened.open);
  const end = start === -1 ? -1 : text.indexOf(`</${opened.tag}`, start);
  return end === -1 ? null : text.slice(start + 1, end).trim();
}

/**
 * The report of a helper's note, for an event or a run written before the report was a field: what stands between the
 * fence's marks; else what follows the head of the helper's end, without what the note adds after it; else the note
 * without its leading "[system note]" line. Nothing of the note's words to the model is left: no "[system note]", no run
 * id, no fence. A text that carries none of these marks is returned whole.
 * @param {string} note
 * @returns {string}
 */
export function reportWords(note) {
  const inside = fenced(note);
  if (inside !== null) {
    return inside;
  }
  const head = HEAD.exec(note);
  let words = note;
  if (head !== null) {
    words = note.slice(head.index + head[0].length);
  } else if (note.trimStart().startsWith("[system note]")) {
    words = note.slice(note.indexOf("\n") === -1 ? note.length : note.indexOf("\n") + 1);
  }
  words = words.trim();
  // The trailers come in any order after the report (the step's line, then the lead's): peel them from the end.
  let before = "";
  while (before !== words) {
    before = words;
    for (const trailer of TRAILERS) {
      words = words.replace(trailer, "").trimEnd();
    }
  }
  return words;
}

/**
 * The report a steer event brings, from its fields or, written before them, from its note's words.
 * @param {Record<string, unknown>} data
 * @param {string} text the event's note
 * @returns {HelperReport}
 */
export function helperReportFrom(data, text) {
  return helperReportOf(data) ?? { report: reportWords(text), agentId: null, agentName: null, group: false };
}
