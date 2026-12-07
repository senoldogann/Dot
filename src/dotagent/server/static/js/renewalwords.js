// The line a renewal of the run's Claude Code session leaves in the conversation (issue 1864): the event Dot writes when
// a session had grown long and the run goes on in a new one (items 2474 and 2634), saying the step the move came at
// when it has one. A renewal as a run starts writes `at_step: null`, and an event written before `at_step` existed has
// no key at all: both say the line without a step.

import { t } from "./i18n.js";

/**
 * The words of a `claude_code_session_renewed` event: one line, with the step the move came at when the event has one.
 * Pure.
 * @param {{ at_step?: unknown }} data the event's data
 * @returns {string}
 */
export function renewalWords(data) {
  return typeof data.at_step === "number" ? t("timeline.sessionRenewedAt", { step: data.at_step }) : t("timeline.sessionRenewed");
}
