// How a drag of the conversation to the left reads and how far it slides the messages to show when each was written (item
// 2450), as DotNext's. Pure, so that it runs under Node without a page.

/** How wide the column of times is that a drag to the left opens at the right of the messages, in CSS pixels. */
export const TIME_COLUMN_PX = 64;

/** How far a finger moves before its drag is read as across or down, in CSS pixels. */
export const DRAG_SLOP_PX = 10;

/**
 * What a finger that moved `dx` across and `dy` down from where it touched is doing: "reveal" for a drag to the left
 * that is more across than down (half again as much), "other" for anything else once it moved past the slop (a scroll,
 * a drag to the right that quotes or goes back), "undecided" before.
 * @param {number} dx
 * @param {number} dy
 * @returns {"reveal" | "other" | "undecided"}
 */
export function dragIntent(dx, dy) {
  if (Math.hypot(dx, dy) < DRAG_SLOP_PX) {
    return "undecided";
  }
  return dx < 0 && Math.abs(dx) > Math.abs(dy) * 1.5 ? "reveal" : "other";
}

/**
 * How far the messages slide left for a drag of `dx` (negative to the left): the finger's own way up to the column's
 * width, then a fifth of the rest, a rubber band; nothing for a drag to the right.
 * @param {number} dx
 * @returns {number} the slide, zero or more
 */
export function revealOffset(dx) {
  const pulled = Math.max(0, -dx);
  return pulled <= TIME_COLUMN_PX ? pulled : TIME_COLUMN_PX + (pulled - TIME_COLUMN_PX) / 5;
}
