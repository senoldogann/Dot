// How many rows a section of the sidebar shows before its "Show more" (item 2281, the owner's ask of 2026-12-01: "at
// most three in each category, the rest behind show more, that folds and unfolds"): pure, so the node tests read it
// (sidebar.js draws the rows and the button).

/** The rows a section shows while it is not opened. */
export const SECTION_ROWS = 3;

/**
 * The items of a section to draw and how many stand behind its "Show more": all of them while it is `open` or holds no
 * more than SECTION_ROWS, else the first SECTION_ROWS and the one that is open on the page (`isCurrent`), wherever it
 * stands, so that the chat on screen is never hidden from the list.
 * @template T
 * @param {readonly T[]} items
 * @param {boolean} open
 * @param {(item: T) => boolean} isCurrent
 * @returns {{shown: T[], hidden: number}}
 */
export function cappedItems(items, open, isCurrent) {
  if (open || items.length <= SECTION_ROWS) {
    return { shown: [...items], hidden: 0 };
  }
  const shown = items.filter((item, index) => index < SECTION_ROWS || isCurrent(item));
  return { shown, hidden: items.length - shown.length };
}

/**
 * What a section's button says, or null when it has none: "Show N more" while some stand behind it, "Show less" while it
 * is open over more than SECTION_ROWS.
 * @param {number} total
 * @param {number} hidden
 * @param {boolean} open
 * @returns {"more" | "less" | null}
 */
export function capToggle(total, hidden, open) {
  if (hidden > 0) {
    return "more";
  }
  return open && total > SECTION_ROWS ? "less" : null;
}
