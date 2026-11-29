// When a chat follows its new words to its end (item 2110), the iPhone app's rule (`followsAfterScroll` in DotEngine's
// ChatRules.swift): the reader's own move up stops the follow at once, even a few pixels from the end; only the end itself
// starts it again, by the reader's scroll back there or the way-down button. A move up that is not the reader's (a row
// that closed, a table that settled) stops nothing. Pure, so that it runs under Node without a page.

/** How near the end counts as the end: the slack a fractional scroll leaves, never a wheel's step. */
export const END_SLACK_PX = 8;
/** How long after the reader's wheel, touch or key a move of the page is taken as theirs. */
export const READER_MS = 400;
/** A move up this far from the end is the reader's even with no wheel, touch or key seen (find in page, a scrollbar). */
export const FAR_PX = 140;

/** The keys that move a page toward its start. */
const UP_KEYS = new Set(["ArrowUp", "PageUp", "Home"]);

/**
 * Whether a page whose end is `distance` pixels below what shows is at its end.
 * @param {number} distance
 */
export function atEnd(distance) {
  return distance <= END_SLACK_PX;
}

/**
 * Whether the chat follows after a scroll of its page.
 * @param {{ following: boolean, distance: number, movedUp: boolean, byReader: boolean }} facts `distance` from what shows to
 *   the end; `movedUp` that the page moved toward its start; `byReader` that the reader's wheel, touch or key came just before.
 */
export function followsAfterScroll(facts) {
  if (facts.movedUp && (facts.byReader || facts.distance > FAR_PX)) {
    return false;
  }
  if (atEnd(facts.distance)) {
    return true;
  }
  return facts.following;
}

/**
 * Whether a wheel, a finger or a key says the reader moves the page up, before the page has moved: the follow stops then,
 * so the next word does not pull them back down.
 * @param {{ type: "wheel", deltaY: number } | { type: "touchmove", fingerDown: number } | { type: "keydown", key: string, inField: boolean }} intent
 *   `fingerDown` is how far the finger went down since it last moved (a finger going down moves the page up).
 */
export function readerMovesUp(intent) {
  if (intent.type === "wheel") {
    return intent.deltaY < 0;
  }
  if (intent.type === "touchmove") {
    return intent.fingerDown > 0;
  }
  return !intent.inField && UP_KEYS.has(intent.key);
}
