import { el } from "./dom.js";
import { t } from "./i18n.js";
import { readPref, writePref } from "./prefs.js";

const KEY = "dot.sidebarWidth";
const DEFAULT_WIDTH = 280;
const MIN_WIDTH = 220;
const MAX_WIDTH = 480;
const KEY_STEP = 16;

/**
 * @param {HTMLElement} frame
 * @param {HTMLElement} sidebar
 */
export function installSidebarResize(frame, sidebar) {
  const handle = el("div", {
    class: "side-resize",
    tabindex: 0,
    role: "separator",
    "aria-label": t("sidebar.resize"),
    "aria-controls": sidebar.id,
    "aria-orientation": "vertical",
    "aria-valuemin": MIN_WIDTH,
  });
  sidebar.append(handle);

  const stored = readPref(KEY);
  const saved = stored === null ? DEFAULT_WIDTH : Number(stored);
  let preferred = Number.isInteger(saved) && saved >= MIN_WIDTH && saved <= MAX_WIDTH ? saved : DEFAULT_WIDTH;
  let maximum = MAX_WIDTH;
  let width = 0;
  let pending = 0;
  let animation = 0;
  /** @type {{ id: number, x: number, width: number } | null} */
  let drag = null;

  /** @param {number} next */
  function paint(next) {
    const clamped = Math.min(maximum, Math.max(MIN_WIDTH, Math.round(next)));
    if (clamped !== width) {
      width = clamped;
      frame.style.setProperty("--sidebar-w", `${width}px`);
      handle.setAttribute("aria-valuenow", String(width));
    }
  }

  function measure() {
    maximum = Math.min(MAX_WIDTH, Math.floor(window.innerWidth * 0.45));
    // The drawer can be narrower than the minimum and has its own width.
    maximum = Math.max(MIN_WIDTH, maximum);
    handle.setAttribute("aria-valuemax", String(maximum));
    paint(drag === null ? preferred : pending);
  }

  function stopDrag() {
    if (drag === null) return;
    cancelAnimationFrame(animation);
    animation = 0;
    const { id } = drag;
    drag = null;
    delete frame.dataset.resizingSidebar;
    if (handle.hasPointerCapture(id)) handle.releasePointerCapture(id);
  }

  /** @param {number} next */
  function save(next) {
    paint(next);
    preferred = width;
    writePref(KEY, String(preferred));
  }

  handle.addEventListener("pointerdown", (event) => {
    if (!event.isPrimary || event.button !== 0 || drag !== null) return;
    drag = { id: event.pointerId, x: event.clientX, width };
    pending = width;
    handle.setPointerCapture(event.pointerId);
    frame.dataset.resizingSidebar = "";
  });

  handle.addEventListener("pointermove", (event) => {
    if (drag?.id !== event.pointerId) return;
    pending = drag.width + event.clientX - drag.x;
    if (animation === 0) {
      animation = requestAnimationFrame(() => {
        animation = 0;
        paint(pending);
      });
    }
  });

  handle.addEventListener("pointerup", (event) => {
    if (drag?.id !== event.pointerId) return;
    if (event.clientX !== drag.x || pending !== drag.width) {
      save(drag.width + event.clientX - drag.x);
    }
    stopDrag();
  });

  function cancelDrag() {
    if (drag === null) return;
    stopDrag();
    paint(preferred);
  }

  handle.addEventListener("lostpointercapture", cancelDrag);
  handle.addEventListener("dblclick", () => save(DEFAULT_WIDTH));
  handle.addEventListener("keydown", (event) => {
    if (drag !== null) return;
    switch (event.key) {
      case "ArrowLeft":
        save(width - KEY_STEP);
        break;
      case "ArrowRight":
        save(width + KEY_STEP);
        break;
      case "Home":
        save(MIN_WIDTH);
        break;
      case "End":
        save(maximum);
        break;
      default:
        return;
    }
    event.preventDefault();
  });

  measure();
  window.addEventListener("resize", measure);
  return {
    cancelDrag,
    dispose() {
      cancelDrag();
      window.removeEventListener("resize", measure);
    },
  };
}
