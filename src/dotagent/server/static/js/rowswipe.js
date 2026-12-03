// A finger's swipe to the left on a row of the sidebar (item 2465), as the phone's lists swipe: the row follows the
// finger with what it does written at its right (`data-swipe-label`), and a release past ROW_SWIPE_PX does it. Only on
// a phone's width with a touch screen; the row's menu holds the same choice for a mouse and a screen reader.

import { swipeActs, swipePull } from "./hiding.js";
import { PHONE } from "./layout.js";

/**
 * Let a swipe to the left on `row` run `act`, saying `label` as the row moves. The drawer's own swipe to the left
 * (sidebar.js `closesOnSwipe`) is not told of a swipe the row took.
 * @param {HTMLElement} row
 * @param {string} label
 * @param {() => void} act
 */
export function swipeToAct(row, label, act) {
  /** @type {{ x: number, y: number } | null} */
  let start = null;
  row.dataset.swipeLabel = label;
  const settle = () => {
    start = null;
    row.removeAttribute("data-swiping");
    row.style.removeProperty("--swipe");
  };
  row.addEventListener(
    "touchstart",
    (event) => {
      const touch = event.touches.length === 1 ? event.touches[0] : null;
      start = touch === null || !PHONE.matches ? null : { x: touch.clientX, y: touch.clientY };
    },
    { passive: true },
  );
  row.addEventListener(
    "touchmove",
    (event) => {
      const touch = event.touches[0];
      if (start === null || touch === undefined) {
        return;
      }
      const pull = swipePull(touch.clientX - start.x, touch.clientY - start.y);
      row.toggleAttribute("data-swiping", pull < 0);
      row.style.setProperty("--swipe", `${pull}px`);
    },
    { passive: true },
  );
  row.addEventListener(
    "touchend",
    (event) => {
      const touch = event.changedTouches[0];
      if (start !== null && touch !== undefined && swipeActs(touch.clientX - start.x, touch.clientY - start.y)) {
        // The row took the swipe: the drawer that holds it stays open.
        event.stopPropagation();
        settle();
        act();
        return;
      }
      settle();
    },
    { passive: true },
  );
  row.addEventListener("touchcancel", settle, { passive: true });
}
