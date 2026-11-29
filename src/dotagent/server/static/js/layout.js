// How the pages are laid out. Folding the tool steps and showing the inspector follow the theme until the user decides
// otherwise; the sidebar remembers whether it was open. Everything is kept per browser (see prefs.js).

import { readFolds, readPref, writePref } from "./prefs.js";
import { themeInUse } from "./theme.js";
import { t } from "./i18n.js";

const FOLD_KEY = "dot.foldSteps";
const INSPECTOR_KEY = "dot.inspector";
const SIDEBAR_KEY = "dot.sidebar";
const DENSITY_KEY = "dot.density";
const WORK_KEY = "dot.work";
// The chats whose This chat panel chose to show their steps or not, by their thread ids (`setChatSteps`).
const CHAT_STEPS_KEY = "dot.chatSteps";
// What a chat shows of a run's work (item 663): every step, one line of what the run does now (workstatus.js), or the
// run told as a conversation (item 1976): Dot's short messages of what it turns to, and that line under them; the choice
// is `data-work` on the page, which run.css reads.
export const WORK_SHOWN = [
  { id: "steps", label: t("layout.everyStep"), hint: t("layout.itsThoughtsCommandsAndSteps") },
  { id: "status", label: t("layout.whatItIsDoing"), hint: t("layout.oneLineThatSaysWhat") },
  { id: "messages", label: t("layout.messagesOnly"), hint: t("layout.dotTellsWhatItTurns") },
];
// What a chat shows of the work until the owner chooses (item 830): the conversation, as people chat, with one line of
// what the run does now; the steps are a press away.
const DEFAULT_WORK = "status";
// How close the rows, cards and stacks sit (the paddings are tokens in app.css, switched by `data-density` on the page).
export const DENSITIES = [
  { id: "comfortable", label: t("layout.comfortable"), hint: t("layout.roomAroundEveryRowAnd") },
  { id: "compact", label: t("layout.compact"), hint: t("layout.rowsCardsAndListsSit") },
];
const DEFAULT_DENSITY = "comfortable";

function choice(key) {
  const stored = readPref(key);
  return stored === "on" ? true : stored === "off" ? false : null;
}

function remember(key, value) {
  writePref(key, value ? "on" : "off");
}

/** Whether the tool steps of a run start folded, each stretch of work into its one line ("Ran 2 commands"). */
export function foldSteps() {
  const chosen = choice(FOLD_KEY);
  return chosen === null ? themeInUse().foldSteps : chosen;
}

export function setFoldSteps(value) {
  remember(FOLD_KEY, value);
}

/** Whether the run page shows its side panel when there is room for it. */
export function showInspector() {
  const chosen = choice(INSPECTOR_KEY);
  return chosen === null ? themeInUse().inspector : chosen;
}

export function setShowInspector(value) {
  remember(INSPECTOR_KEY, value);
}

/** True once the user decided one of the layout choices themselves, so it no longer follows the theme. */
export function hasOwnLayout() {
  return choice(FOLD_KEY) !== null || choice(INSPECTOR_KEY) !== null;
}

/** Hand the layout choices back to the theme. */
export function followTheme() {
  writePref(FOLD_KEY, "theme");
  writePref(INSPECTOR_KEY, "theme");
}

function isDensity(id) {
  return DENSITIES.some((density) => density.id === id);
}

/** The density on the page now. */
export function currentDensity() {
  const id = document.documentElement.dataset.density;
  return isDensity(id) ? id : DEFAULT_DENSITY;
}

/** Put the saved density on the page; call it before anything is drawn. */
export function applyStoredDensity() {
  const stored = readPref(DENSITY_KEY);
  document.documentElement.dataset.density = isDensity(stored) ? stored : DEFAULT_DENSITY;
}

/** Switch the density and remember the choice. */
export function chooseDensity(id) {
  if (!isDensity(id)) {
    throw new Error(`unknown density: ${id}`);
  }
  document.documentElement.dataset.density = id;
  writePref(DENSITY_KEY, id);
}

function isWork(id) {
  return WORK_SHOWN.some((option) => option.id === id);
}

/** What a chat shows of a run's work now: "steps", "status" or "messages". */
export function currentWork() {
  const id = document.documentElement.dataset.work;
  return isWork(id) ? id : DEFAULT_WORK;
}

/** What Settings chose for every chat to show of the work. */
function storedWork() {
  const stored = readPref(WORK_KEY);
  return isWork(stored) ? stored : DEFAULT_WORK;
}

/** Put the saved choice of what a chat shows of the work on the page; call it before anything is drawn, and as a chat's
 * page goes, which may have shown its own (`applyChatWork`). */
export function applyStoredWork() {
  document.documentElement.dataset.work = storedWork();
}

/** Whether the chat `threadId` shows its steps, where its This chat panel set it (DotNext's item 1915: a chat's own
 * "Show steps" over the one of Settings), else null. Kept per browser, by the chat. */
function chatSteps(threadId) {
  const kept = readFolds(CHAT_STEPS_KEY)[threadId];
  return typeof kept === "boolean" ? kept : null;
}

/** Whether the chat `threadId` shows its steps now: its own choice, else whether Settings shows every step. */
export function stepsShown(threadId) {
  return chatSteps(threadId) ?? storedWork() === "steps";
}

/** Put on the page what the chat `threadId` shows of the work: every step or the messages alone when its panel chose,
 * else what Settings chose. */
export function applyChatWork(threadId) {
  const own = chatSteps(threadId);
  document.documentElement.dataset.work = own === null ? storedWork() : own ? "steps" : "messages";
}

/** Show or hide the steps of the chat `threadId` alone (its This chat panel's switch), and put it on the page. */
export function setChatSteps(threadId, shown) {
  writePref(CHAT_STEPS_KEY, JSON.stringify({ ...readFolds(CHAT_STEPS_KEY), [threadId]: shown }));
  applyChatWork(threadId);
}

/** Switch what a chat shows of the work and remember the choice. */
export function chooseWork(id) {
  if (!isWork(id)) {
    throw new Error(`unknown choice of the work shown: ${id}`);
  }
  document.documentElement.dataset.work = id;
  writePref(WORK_KEY, id);
}

/** Whether the sidebar is open on a wide screen; open until the user hides it. */
export function sidebarOpen() {
  return readPref(SIDEBAR_KEY) !== "closed";
}

export function setSidebarOpen(value) {
  writePref(SIDEBAR_KEY, value ? "open" : "closed");
}

const STAGEBAR_PROPERTY = "--stagebar-h";

/** Keep `element`'s height in the CSS property `property` on `holder` as it changes. Returns the function that stops it. */
export function trackHeight(element, holder, property) {
  function measure() {
    holder.style.setProperty(property, `${element.offsetHeight}px`);
  }
  const observer = new ResizeObserver(measure);
  observer.observe(element);
  measure();
  return () => observer.disconnect();
}

/** Keep the stage bar's height in `--stagebar-h` on the page element, so the run's head and side panel can stay under
 * it: the banner, the density and the window's width all change that height. Returns the function that stops it. */
export function trackStagebar(stagebar) {
  return trackHeight(stagebar, document.documentElement, STAGEBAR_PROPERTY);
}

/** Draw the hairline under the stage bar only while the page has scrolled under it (item 1329, as the reference app's bar): the
 * window's own scroll on a Mac, the conversation's on a phone, where it alone scrolls (item 352). The bar says it with
 * `data-scrolled`. Returns the function that stops it. */
export function trackScrolled(stagebar) {
  function read() {
    const thread = document.querySelector(".run-thread");
    stagebar.toggleAttribute("data-scrolled", window.scrollY > 0 || (thread !== null && thread.scrollTop > 0));
  }
  function readAfterRoute() {
    requestAnimationFrame(read);
  }
  // Scroll events do not bubble: the capture on the document hears the conversation's and any box's.
  document.addEventListener("scroll", read, { capture: true, passive: true });
  window.addEventListener("hashchange", readAfterRoute);
  read();
  return () => {
    document.removeEventListener("scroll", read, { capture: true });
    window.removeEventListener("hashchange", readAfterRoute);
  };
}

const TOUCH_FIRST = window.matchMedia("(hover: none) and (pointer: coarse)");
// A phone held upright, which gets the phone layout (items 294 to 298); the stylesheets share the
// width.
export const PHONE = window.matchMedia("(max-width: 720px)");

/** `narrow` on a phone's width, `wide` elsewhere: for words that a box cannot shorten with an ellipsis, as a
 * textarea's placeholder, which a phone's one line cuts off in the middle of a word. */
export function narrowOr(narrow, wide) {
  return PHONE.matches ? narrow : wide;
}

/** Whether the page is used by touch first, on a phone or a tablet: a box that takes the focus there opens the screen's
 * keyboard over half the page, so a page leaves the caret for a tap as it opens (item 293). */
export function touchFirst() {
  return TOUCH_FIRST.matches;
}

// iOS does not always tell of the last step of the keyboard's slide (iOS 26.5): after a change, the seen part is read
// again on every frame until it has held still for this many.
const STILL_FRAMES = 30;

/** Follow the part of the page that is seen (items 275 and 293). iOS's keyboard pans the page without resizing it, and
 * iOS 26 can leave it panned once the keyboard has gone: what is fixed to the window or sticks to its edges would go
 * out of sight at the top and leave a band at the bottom. `--seen-top` on the page element is how far the seen part
 * starts below the window's top, `--seen-bottom` how far it ends above the window's bottom (below it, negative); the
 * top bar, the dock, the drawers, the scrims and the dialogs stand on them (app.css, shell.css, run.css). The window's
 * bottom is that of the box what is fixed stands in, measured with an element fixed to its top and bottom
 * (`.seen-box`): with the keyboard up, iOS 26.5 shrinks `innerHeight` (to 636 px) and not that box (796 px). Returns the
 * function that stops it. */
export function followSeen() {
  const seen = window.visualViewport;
  const root = document.documentElement.style;
  const box = document.createElement("div");
  box.className = "seen-box";
  box.setAttribute("aria-hidden", "true");
  document.body.append(box);
  let top = null;
  let bottom = null;
  let still = 0;
  let frame = 0;

  /** Write where the seen part is; true when it moved. */
  function place() {
    const nextTop = Math.max(0, Math.round(seen.offsetTop));
    const nextBottom = Math.round(box.getBoundingClientRect().height - seen.offsetTop - seen.height);
    if (nextTop === top && nextBottom === bottom) {
      return false;
    }
    top = nextTop;
    bottom = nextBottom;
    root.setProperty("--seen-top", `${top}px`);
    root.setProperty("--seen-bottom", `${bottom}px`);
    return true;
  }

  function watch() {
    still = place() ? 0 : still + 1;
    frame = still < STILL_FRAMES ? requestAnimationFrame(watch) : 0;
  }

  function changed() {
    place();
    still = 0;
    if (frame === 0) {
      frame = requestAnimationFrame(watch);
    }
  }

  /** @type {Array<[EventTarget, string]>} */
  const sources = [
    [seen, "resize"],
    [seen, "scroll"],
    [window, "resize"],
    [document, "focusin"],
    [document, "focusout"],
  ];
  for (const [source, kind] of sources) {
    source.addEventListener(kind, changed);
  }
  place();
  return () => {
    for (const [source, kind] of sources) {
      source.removeEventListener(kind, changed);
    }
    cancelAnimationFrame(frame);
    box.remove();
  };
}
