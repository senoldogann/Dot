/**
 * When each message was written, a drag away (item 2450): on a touch screen a finger that drags the conversation to the
 * left slides every row of it a little to the left, and a column at the right shows the time of each message of yours
 * and of Dot's; letting go springs them back. Only a drag more across than down is the reveal's: a scroll stays the
 * page's, a drag to the right is left alone (the phone's own way back), and a drag that starts in something that
 * scrolls across itself (a table, a block of code) is that box's. A pointer that can rest has the time in each
 * message's foot, which shows where it rests (app.css), so the reveal is the touch screen's alone.
 *
 * Its states are explicit: `idle`, `pressing` from a touch until it is read as across or not, `revealing` while the
 * finger slides the rows, `ignoring` for the rest of a touch that is not the reveal's.
 */
import { DRAG_SLOP_PX, dragIntent, revealOffset } from "./revealrules.js";
import { el } from "./dom.js";
import { uiLocale } from "./i18n.js";

// The conversation that scrolls, and the messages a time is shown beside.
const THREAD = ".run-thread";
const MESSAGES = ".user-message, article.answer, .bubble.say, .turn-say";
// The time each message's foot holds (messages.js).
const STAMP = ":scope > :is(.message-foot, .answer-foot, .say-foot) time.message-time";
// What takes a touch of its own: a control, a field, and a box that scrolls across.
const OWN_TOUCH = "button, a, input, textarea, select, summary, [contenteditable], .code-block, pre, .table-wrap";
// A screen with no pointer to rest, whose messages show no foot (app.css).
const NO_HOVER = window.matchMedia("(hover: none)");
const REDUCED_MOTION = window.matchMedia("(prefers-reduced-motion: reduce)");
const HOUR_MINUTE = new Intl.DateTimeFormat(uiLocale(), { hour: "2-digit", minute: "2-digit", hour12: false });
// How long the rows take to go back, on the calm easing of every motion of the page (docs/daemon.md).
const SPRING_MS = 220;

/** Whether `node`, or a box between it and `thread`, scrolls across: a drag that starts there is its own. */
function scrollsAcross(node, thread) {
  for (let at = node; at !== null && at !== thread; at = at.parentElement) {
    if (at.scrollWidth > at.clientWidth + 1) {
      const across = getComputedStyle(at).overflowX;
      if (across === "auto" || across === "scroll") {
        return true;
      }
    }
  }
  return false;
}

/** The time column of the messages of `thread` in sight: one quiet time each, at the right edge of the thread. */
function timeColumn(thread) {
  const box = thread.getBoundingClientRect();
  const column = el("div", { class: "reveal-times", "aria-hidden": "true" });
  for (const message of thread.querySelectorAll(MESSAGES)) {
    const rect = message.getBoundingClientRect();
    if (rect.bottom < box.top || rect.top > box.bottom || rect.height === 0) {
      continue;
    }
    const stamp = message.querySelector(STAMP);
    const iso = stamp?.getAttribute("datetime");
    if (!iso) {
      continue;
    }
    const time = el("span", { class: "reveal-time" }, HOUR_MINUTE.format(new Date(iso)));
    time.style.top = `${rect.top - box.top + thread.scrollTop + Math.min(rect.height, 40) / 2}px`;
    column.append(time);
  }
  return column;
}

/**
 * Slide the conversation under `root` to show its messages' times when a finger drags it to the left.
 * @param {Document | HTMLElement} root
 */
export function listenForTimeDrags(root) {
  /** @type {"idle" | "pressing" | "revealing" | "ignoring"} */
  let state = "idle";
  let start = { x: 0, y: 0 };
  let pointer = -1;
  /** @type {HTMLElement | null} */
  let thread = null;
  /** @type {HTMLElement | null} */
  let column = null;
  let frame = 0;
  let offset = 0;

  const slide = (by, springing) => {
    if (thread === null) {
      return;
    }
    for (const child of thread.children) {
      const row = /** @type {HTMLElement} */ (child);
      row.style.transition = springing && !REDUCED_MOTION.matches ? `translate ${SPRING_MS}ms cubic-bezier(0.4, 0, 0.2, 1)` : "";
      row.style.translate = by === 0 ? "" : `${-by}px 0`;
    }
  };

  const begin = () => {
    if (thread === null) {
      return;
    }
    state = "revealing";
    column = timeColumn(thread);
    thread.classList.add("revealing");
    // First, so that no rule of the rows after the first (a margin over each) moves it.
    thread.prepend(column);
  };

  const end = () => {
    cancelAnimationFrame(frame);
    const was = thread;
    const shown = column;
    if (state === "revealing" && was !== null) {
      slide(0, true);
      const tidy = () => {
        shown?.remove();
        was.classList.remove("revealing");
        for (const child of was.children) {
          /** @type {HTMLElement} */ (child).style.transition = "";
        }
      };
      if (REDUCED_MOTION.matches) {
        tidy();
      } else {
        setTimeout(tidy, SPRING_MS);
      }
    }
    state = "idle";
    pointer = -1;
    thread = null;
    column = null;
    offset = 0;
  };

  root.addEventListener("pointerdown", (event) => {
    const touch = /** @type {PointerEvent} */ (event);
    const target = touch.target;
    if (state !== "idle" || !NO_HOVER.matches || touch.pointerType !== "touch" || !(target instanceof Element)) {
      return;
    }
    const found = target.closest(THREAD);
    if (!(found instanceof HTMLElement) || target.closest(OWN_TOUCH) !== null || scrollsAcross(target, found)) {
      return;
    }
    state = "pressing";
    pointer = touch.pointerId;
    start = { x: touch.clientX, y: touch.clientY };
    thread = found;
  });
  root.addEventListener("pointermove", (event) => {
    const touch = /** @type {PointerEvent} */ (event);
    if (touch.pointerId !== pointer) {
      return;
    }
    const dx = touch.clientX - start.x;
    const dy = touch.clientY - start.y;
    if (state === "pressing") {
      const intent = dragIntent(dx, dy);
      if (intent === "other") {
        state = "ignoring";
        return;
      }
      if (intent === "undecided") {
        return;
      }
      begin();
    }
    if (state !== "revealing") {
      return;
    }
    // The slide starts where the drag was read, not with a jump of the slop.
    offset = revealOffset(dx + DRAG_SLOP_PX);
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => slide(offset, false));
  });
  root.addEventListener("pointerup", (event) => {
    if (/** @type {PointerEvent} */ (event).pointerId === pointer) {
      end();
    }
  });
  root.addEventListener("pointercancel", (event) => {
    if (/** @type {PointerEvent} */ (event).pointerId === pointer) {
      end();
    }
  });
}
