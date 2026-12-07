// How many rows a long list of the side panel shows before its "Show N more" (item 2765, the owner's ask of 2026-12-07,
// after a developer tool's right panel): pure, so the node tests read it (panels.js draws the rows and the button).

/** The rows a list shows while it is not opened; a list of no more rows than this shows them all. */
export const PANEL_ROWS = 5;

/**
 * How many of `total` rows a list shows: all of them while it is `open` or holds no more than PANEL_ROWS, else the first
 * PANEL_ROWS.
 * @param {number} total
 * @param {boolean} open
 * @returns {number}
 */
export function rowsShown(total, open) {
  return open || total <= PANEL_ROWS ? total : PANEL_ROWS;
}

/**
 * What a list's button says, or null when it has none: "more" with how many rows stand behind it, "less" while it is open
 * over more than PANEL_ROWS.
 * @param {number} total
 * @param {boolean} open
 * @returns {{ kind: "more", hidden: number } | { kind: "less" } | null}
 */
export function rowsToggle(total, open) {
  if (total <= PANEL_ROWS) {
    return null;
  }
  return open ? { kind: "less" } : { kind: "more", hidden: total - PANEL_ROWS };
}
