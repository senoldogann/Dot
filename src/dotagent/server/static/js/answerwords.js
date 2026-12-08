// A run's answer as the conversation shows it: pure, so that it is tested without a page.

// The mark under which the daemon writes what the goal check made of a run's answer (`store/endings.py`).
const GOAL_CHECK_MARK = "\n\n---\nGoal check: ";

/**
 * A run's answer as the owner reads it: its words before the goal check's note, if it has one (item 2130: the note,
 * "the goal waits on the owner, who is asked above…", stood under the answer as a paragraph of its own). The note is
 * the run's own business, which its record keeps.
 * @param {string} result the run's result
 * @returns {string}
 */
export function answerWords(result) {
  const mark = result.indexOf(GOAL_CHECK_MARK);
  return mark === -1 ? result : result.slice(0, mark).trimEnd();
}

/**
 * What the goal check made of a run's end, its last note, for the run's panel; "" when it has none.
 * @param {string} result the run's result
 * @returns {string}
 */
export function goalCheckNote(result) {
  const mark = result.lastIndexOf(GOAL_CHECK_MARK);
  return mark === -1 ? "" : result.slice(mark + GOAL_CHECK_MARK.length).trim();
}

// The mark under which the daemon puts the owner's answer to a question of a run into the goal of the run that carries
// the work on (`agent/owner_words.py`, `RunManager._launch_answer`): the goal of the run the answer came from, then this.
const ANSWER_MARK = "\n\n(Answer to a question of the run) ";

/**
 * A run's goal as the conversation shows it as the owner's message: the answer alone when an answer to a question of the
 * run started it. The request it goes on with is in the chat already, as the message of the run that asked, and shown
 * again it read as the same message sent twice. Any other goal is shown whole.
 * @param {string} goal the run's goal
 * @returns {string}
 */
export function messageWords(goal) {
  const mark = goal.lastIndexOf(ANSWER_MARK);
  return mark === -1 ? goal : goal.slice(mark + ANSWER_MARK.length).trim();
}
