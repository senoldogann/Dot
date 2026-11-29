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
