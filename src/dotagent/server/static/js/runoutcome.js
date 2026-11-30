// How a run ended as the conversation and the sidebar show it, from what the store keeps of it. Pure, so the node tests
// read it without a page.

/**
 * How a run ended as the conversation shows it (item 1061): a run stored failed that said what it needs from the owner
 * (`finish` with `success: false` and `needs_from_user`: an approval to send, a sign-in) waits on them, which is not a
 * failure of its work; on the owner's Dot five such answers of six "failed" ones in five days said "The task failed".
 * A run the daemon ended done as far as it can go, waiting on the owner (`waiting` of its `run_finished`, item 2070),
 * waits on them too. A run stored failed with the reason `unverified` (item 2096) ended not verified: an act of it no
 * call was seen to hold, which is neither done nor a failure of its work.
 * @param {string} status the run's stored status
 * @param {string} needs what the run said it needs from the owner, "" for nothing
 * @param {boolean} waiting whether the daemon ended it waiting on the owner
 * @param {string | null | undefined} endReason why the run ended as the store keeps it, null when not known
 * @returns {string}
 */
export function outcomeOf(status, needs, waiting, endReason) {
  if (isUnverified(status, endReason)) {
    return "unverified";
  }
  return waiting || (status === "failed" && needs.trim() !== "") ? "waiting" : status;
}

/**
 * Whether a run ended not verified (item 2096): stored failed, with the reason `unverified`, or with the reason
 * `goal_check_refused` or `goal_check_unavailable`, whose answer the goal check did not accept or could not check (item
 * 2249): the run finished with its work and Dot could not confirm all of it, which the page says so, not "The task failed" or that it stopped before it was done.
 * @param {string} status the run's stored status
 * @param {string | null | undefined} endReason why the run ended as the store keeps it, null when not known
 */
export function isUnverified(status, endReason) {
  return status === "failed" && ["unverified", "goal_check_refused", "goal_check_unavailable"].includes(endReason ?? "");
}
