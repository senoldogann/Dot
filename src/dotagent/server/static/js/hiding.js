// Hide instead of delete (item 2465): a chat or a bot the owner hides leaves the list for its Hidden fold at the foot,
// with nothing else changed; one that waits for the owner stays in sight (a payment's ask above all). And a finger's
// swipe to the left on a row, which hides it (or, under Hidden, brings it back). Pure, so the node tests read it
// (rowswipe.js puts the swipe on a row, sidebar.js the folds).

/** How far a finger draws a row to the left before its release acts. */
export const ROW_SWIPE_PX = 72;
/** How far the row follows the finger at most. */
export const ROW_SWIPE_MOST_PX = 120;

/**
 * Whether a chat stands under Hidden: the owner hid it (`hidden_at`), and nothing of it waits for them. The sidebar's
 * chats that wait stand above the list, Needs you, whatever their flag; this is for the rows below it.
 * @param {{ hidden_at?: number | null }} chat
 * @returns {boolean}
 */
export function isHiddenChat(chat) {
  return chat.hidden_at !== null && chat.hidden_at !== undefined;
}

/**
 * Whether a bot's or a group chat's row stands under Hidden: the owner hid it and none of its chats waits for them
 * (`state` "needs": its row stays in sight while it asks). Dot is never hidden.
 * @param {{ hidden: boolean, state: string }} entry
 * @returns {boolean}
 */
export function isHiddenOwner(entry) {
  return entry.hidden && entry.state !== "needs";
}

/**
 * How far a row follows a finger that moved `dx`, `dy` from where it touched: to the left only, while the move is
 * more across than down, and never past ROW_SWIPE_MOST_PX; 0 otherwise (a scroll of the list).
 * @param {number} dx
 * @param {number} dy
 * @returns {number}
 */
export function swipePull(dx, dy) {
  return dx < 0 && Math.abs(dy) < Math.abs(dx) / 2 ? Math.max(dx, -ROW_SWIPE_MOST_PX) : 0;
}

/**
 * Whether a finger let go `dx`, `dy` from where it touched acts on the row: drawn to the left past ROW_SWIPE_PX, more
 * across than down.
 * @param {number} dx
 * @param {number} dy
 * @returns {boolean}
 */
export function swipeActs(dx, dy) {
  return swipePull(dx, dy) <= -ROW_SWIPE_PX;
}
