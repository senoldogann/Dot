// How a run ended as the conversation and the sidebar show it, from what the store keeps of it. Pure, so the node tests
// read it without a page.

/**
 * The line of an end the goal check did not accept, by its cause (item 2502): only the evidence was not enough. The
 * check's own trouble (`CHECK_TROUBLE`) is no end the owner reads (item 2981).
 * @type {Record<string, string>}
 */
const CAUSE_LINE = {
  unmet_evidence: "unmet",
};

/**
 * The reasons a run ended stored failed only because the goal check itself could not give a verdict (items 1402 and
 * 2502): no model could answer it (`unavailable`, and `goal_check_unavailable`, the name stored before), the provider
 * refused it, or its answer was no verdict after its retry. The run's work stands and nothing in it failed, and the
 * owner can do nothing about the check, so the conversation shows such a run as a plain finished answer (item 2981);
 * the store, the run's steps and the run's page under More keep the facts.
 */
const CHECK_TROUBLE = new Set(["unavailable", "goal_check_unavailable", "provider_refusal", "malformed_verdict"]);

/**
 * Whether a run ended stored failed only for the goal check's own trouble (`CHECK_TROUBLE`, item 2981), which the
 * conversation does not tell.
 * @param {string} status the run's stored status
 * @param {string | null | undefined} endReason why the run ended as the store keeps it, null when not known
 */
export function isCheckTrouble(status, endReason) {
  return status === "failed" && CHECK_TROUBLE.has(endReason ?? "");
}

/**
 * The status the conversation shows a run's end under: `done` for one that ended only for the goal check's own trouble
 * (`isCheckTrouble`), else its stored status.
 * @param {string} status the run's stored status
 * @param {string | null | undefined} endReason why the run ended as the store keeps it, null when not known
 * @returns {string}
 */
export function shownStatus(status, endReason) {
  return isCheckTrouble(status, endReason) ? "done" : status;
}

/**
 * How a run ended as the conversation shows it (item 1061): a run stored failed that said what it needs from the owner
 * (`finish` with `success: false` and `needs_from_user`: an approval to send, a sign-in) waits on them, which is not a
 * failure of its work; on the owner's Dot five such answers of six "failed" ones in five days said "The task failed".
 * A run the daemon ended done as far as it can go, waiting on the owner (`waiting` of its `run_finished`, item 2070),
 * waits on them too. A run stored failed with the reason `unverified` (item 2096) ended not verified: an act of it no
 * call was seen to hold, which is neither done nor a failure of its work. An end the goal check did not accept is not
 * verified too, with the line of its cause (`CAUSE_LINE`). A run stored failed with the reason `partial` (item 2581)
 * ended partly done: its answer stands, and an outcome the owner asked for (a plan's page) was not delivered. A run
 * that ended only for the goal check's own trouble (`isCheckTrouble`, item 2981) is a plain finished answer: `done`,
 * unless it said what it needs from the owner: then it waits on them, as a failed run that asks does.
 * @param {string} status the run's stored status
 * @param {string} needs what the run said it needs from the owner, "" for nothing
 * @param {boolean} waiting whether the daemon ended it waiting on the owner
 * @param {string | null | undefined} endReason why the run ended as the store keeps it, null when not known
 * @returns {string}
 */
export function outcomeOf(status, needs, waiting, endReason) {
  if (isPartial(status, endReason)) {
    return "partial";
  }
  if (isUnverified(status, endReason)) {
    return CAUSE_LINE[endReason ?? ""] ?? "unverified";
  }
  // A run stored failed that asks something of the owner waits on them, whatever the goal check's own trouble made of
  // its end: the phone ends it "Waiting for you" too (item 2981).
  return waiting || (status === "failed" && needs.trim() !== "") ? "waiting" : shownStatus(status, endReason);
}

/**
 * Whether a run ended not verified (item 2096): stored failed, with the reason `unverified`, or with a reason the goal
 * check gave when it did not accept the end (`goal_check_refused`, items 2249 and 2502, and each cause of `CAUSE_LINE`):
 * the run finished with its work and Dot could not confirm all of it, which the page says so, not "The task failed" or
 * that it stopped before it was done. Not one the goal check's own trouble ended (`isCheckTrouble`, item 2981).
 * @param {string} status the run's stored status
 * @param {string | null | undefined} endReason why the run ended as the store keeps it, null when not known
 */
export function isUnverified(status, endReason) {
  const reason = endReason ?? "";
  return status === "failed" && (reason === "unverified" || reason === "goal_check_refused" || reason in CAUSE_LINE);
}

/**
 * Whether a run ended partly done (item 2581): stored failed with the reason `partial`, which only the daemon's end
 * writes, never read from the answer. Its answer stands, and an outcome the owner asked for was not delivered: the page
 * says "Partly done" in amber, not "The task failed".
 * @param {string} status the run's stored status
 * @param {string | null | undefined} endReason why the run ended as the store keeps it, null when not known
 */
export function isPartial(status, endReason) {
  return status === "failed" && endReason === "partial";
}

/**
 * Whether a run's end holds two things for the owner, that it is not verified or partly done and what it needs from them
 * (item 2837): both are said once, in one attention block after the answer, with the status as its title and the ask as
 * its words, not in two blocks (one over the answer, one under it). The server allows both fields at once.
 * @param {string} outcome how the run ended as `outcomeOf` says it
 * @param {string} needs what the run said it needs from the owner, "" for nothing
 */
export function asksWhileUnverified(outcome, needs) {
  return needs.trim() !== "" && (outcome === "partial" || outcome === "unverified" || Object.values(CAUSE_LINE).includes(outcome));
}



/**
 * The status worth a desktop Done, Failed or Blocked notification, not the status drawn in the chat. The daemon
 * positively marks a routine look with nothing to follow up; an older event without the mark is told as before.
 * @param {Record<string, unknown>} data the daemon's run_finished event data
 */
export function endAlertStatus(data) {
  const status = data.goal_blocked === true ? "blocked" : data.status;
  if (status === "done" && data.quiet_background_look === true && data.waiting !== true) {
    return null;
  }
  return status === "done" || status === "failed" || status === "blocked" ? status : null;
}
