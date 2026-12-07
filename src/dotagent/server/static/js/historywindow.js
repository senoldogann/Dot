// The window of earlier turns a chat draws as it opens (items 2633 and 2673): its newest few, so a big chat paints the
// turns at its foot and not every turn the page read. The rest of the page is held for "Load earlier activity", which
// draws it from what the chat already holds; the page before is read once that is drawn.

// The turns drawn as a chat opens: the same newest six whose work `loadHistory` reads before the page is drawn
// (READ_FIRST, history.js). Every drawn turn is whole on the first paint, so nothing fills in under the reader while the
// chat opens, and the chat draws six turns' worth of DOM instead of every turn of the page it read.
export const DRAWN_TURNS = 6;

/**
 * The index of the first turn of `earlier` (oldest first) that a chat draws as it opens: its newest `size`.
 * @param {{ id: string }[]} earlier the runs read before the open run, oldest first
 * @param {number} size the turns to draw
 * @returns {number}
 */
export function openingStart(earlier, size) {
  return Math.max(0, earlier.length - Math.max(1, size));
}
