// The life of a question card (item 2683), as the daemon keeps it (agent/question_cards.py): open while it waits; then
// answered (an option tapped, an answer written on it, or a message written in the chat instead of pressing it),
// skipped (dismissed), replaced (the run asked the same question again), closed (the run closed it, as it needs no
// answer now, with its reason) or expired (anything else that ended it unanswered). A card's record says only its
// status; who decided tells the ends apart.

export const CHAT_DECIDER = "chat";
export const REPLACED_DECIDER = "replaced";
export const AGENT_DECIDER = "agent";

/** @typedef {"open" | "answered" | "skipped" | "replaced" | "closed" | "expired"} CardState */

/**
 * The state of a card whose record has `status`, decided by `decidedBy` (an event before item 2683 carries none).
 * @param {string} status
 * @param {string | null} decidedBy
 * @returns {CardState}
 */
export function cardState(status, decidedBy) {
  switch (status) {
    case "pending":
    case "left":
      return "open";
    case "approved":
      return "answered";
    case "denied":
      return "skipped";
    case "expired":
      if (decidedBy === REPLACED_DECIDER) {
        return "replaced";
      }
      return decidedBy === AGENT_DECIDER ? "closed" : "expired";
    default:
      throw new Error(`a question card has no status ${JSON.stringify(status)}`);
  }
}
