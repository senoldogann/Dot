// How a run ended as the conversation and the sidebar show it, from what the store keeps of it. Pure, so the node tests
// read it without a page.

/**
 * The line of an end the goal check did not accept, by its cause (item 2502): the evidence was not enough, the model
 * refused the check, the check came back in a form Dot could not read, or it could not run. `goal_check_unavailable` is
 * the name a check that could not run was stored under before. Each is not verified (`isUnverified`), with its own line.
 * @type {Record<string, string>}
 */
const CAUSE_LINE = {
  unmet_evidence: "unmet",
  provider_refusal: "refused",
  malformed_verdict: "malformed",
  unavailable: "unavailable",
  goal_check_unavailable: "unavailable",
};

/**
 * How a run ended as the conversation shows it (item 1061): a run stored failed that said what it needs from the owner
 * (`finish` with `success: false` and `needs_from_user`: an approval to send, a sign-in) waits on them, which is not a
 * failure of its work; on the owner's Dot five such answers of six "failed" ones in five days said "The task failed".
 * A run the daemon ended done as far as it can go, waiting on the owner (`waiting` of its `run_finished`, item 2070),
 * waits on them too. A run stored failed with the reason `unverified` (item 2096) ended not verified: an act of it no
 * call was seen to hold, which is neither done nor a failure of its work. An end the goal check did not accept is not
 * verified too, with the line of its cause (`CAUSE_LINE`). A run stored failed with the reason `partial` (item 2581)
 * ended partly done: its answer stands, and an outcome the owner asked for (a plan's page) was not delivered.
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
  return waiting || (status === "failed" && needs.trim() !== "") ? "waiting" : status;
}

/**
 * Whether a run ended not verified (item 2096): stored failed, with the reason `unverified`, or with a reason the goal
 * check gave when it did not accept the end or could not check it (`goal_check_refused`, items 2249 and 2502, and each
 * cause of `CAUSE_LINE`): the run finished with its work and Dot could not confirm all of it, which the page says so, not
 * "The task failed" or that it stopped before it was done.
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

