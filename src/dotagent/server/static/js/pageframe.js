/**
 * The pages a run shows in the conversation (`show_page`, item 193). Each sits in a frame sandboxed to its scripts
 * alone, so its origin is opaque: it reads nothing of the UI's and reaches no API. The frame speaks five messages of
 * the MCP Apps protocol with the page's bootstrap (dotagent/server/routes_pages.py): it sends the conversation's
 * colours, type, spacing and corners as CSS variables, at first and on every change; it takes the page's height,
 * between MIN_HEIGHT and MAX_HEIGHT; it passes a pinch on a page full screen to the viewer (item 1056); it opens in the
 * user's browser a link they clicked in the page; and it writes into the message box the words of a choice they tapped
 * in it (item 658). A page that loads another page in its frame is closed, and can be shown again.
 *
 * Since item 651 a page is part of the answer: no title over it and no box round it, on the
 * conversation's own ground, with Full screen (in a dialog of the UI) and Open in the browser over its corner. The
 * height a page took is kept in this browser by its width, so a page shown again stands at its height at once and
 * the conversation does not jump under the reader.
 */
import { el } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { isSaved, savePage } from "./savedstate.js";
import { shownScheme } from "./theme.js";
import { attempt, toast } from "./ui.js";
import { ZOOM_EVENT, openViewer } from "./viewer.js";

const MIN_HEIGHT = 80;
const MAX_HEIGHT = 2000;
// The height a frame took is kept once the page has stood still this long, not at every step of its growth.
const SETTLED_MS = 600;
// The heights pages took, by page and by width (a step of WIDTH_STEP pixels), for the KEPT_PAGES shown last.
const HEIGHTS_KEY = "dot.pageHeights";
const WIDTH_STEP = 40;
const KEPT_PAGES = 100;
const CONTEXT_CHANGED = "ui/notifications/host-context-changed";
const SIZE_CHANGED = "ui/notifications/size-changed";
const OPEN_LINK = "ui/open-link";
const MESSAGE = "ui/message";
const ZOOM = "ui/notifications/zoom";
// The event that carries the words of a choice the user tapped in a page to the message box (item 658): its detail is
// `{ text }`, which the page of the run puts in its box for the user to send, cancelling the event to say it did.
export const PAGE_ANSWER_EVENT = "dot:page-answer";
// The longest words a choice may give the box.
const ANSWER_CHARS = 500;
// The colours of a page (THEME_VARIABLES of dotagent/agent/pages.py), each with the token of the UI it is taken from.
const COLOURS = [
  ["--background", "--bg"],
  ["--foreground", "--text"],
  ["--muted", "--surface-2"],
  ["--muted-foreground", "--muted"],
  ["--card", "--surface"],
  ["--border", "--border-strong"],
  ["--accent", "--accent"],
  ["--accent-foreground", "--on-accent"],
  ["--destructive", "--bad"],
  ["--warning", "--warn"],
  ["--success", "--ok"],
  // The chart palette (item 2116), the same tokens as the UI's.
  ["--chart-1", "--chart-1"],
  ["--chart-2", "--chart-2"],
  ["--chart-3", "--chart-3"],
  ["--chart-4", "--chart-4"],
  ["--chart-5", "--chart-5"],
  ["--chart-6", "--chart-6"],
  ["--chart-7", "--chart-7"],
  ["--chart-8", "--chart-8"],
  ["--chart-seq-1", "--chart-seq-1"],
  ["--chart-seq-2", "--chart-seq-2"],
  ["--chart-seq-3", "--chart-seq-3"],
  ["--chart-seq-4", "--chart-seq-4"],
  ["--chart-seq-5", "--chart-seq-5"],
  ["--chart-div-neg", "--chart-div-neg"],
  ["--chart-div-mid", "--chart-div-mid"],
  ["--chart-div-pos", "--chart-div-pos"],
  ["--chart-pos", "--chart-pos"],
  ["--chart-neg", "--chart-neg"],
];
// The type, spacing and corners of the conversation a page draws with (LAYOUT_VARIABLES of dotagent/agent/pages.py),
// each read from the page element where the UI keeps it: a page's headings, tables and boxes are the chat's own, at
// this browser's type scale and on a phone's text.
const LAYOUT = [
  "--text-3xs",
  "--leading-3xs",
  "--text-2xs",
  "--leading-2xs",
  "--text-xs",
  "--leading-xs",
  "--text-sm",
  "--leading-sm",
  "--text-ui",
  "--leading-ui",
  "--text-md",
  "--leading-md",
  "--text-lg",
  "--leading-lg",
  "--text-xl",
  "--leading-xl",
  "--text-2xl",
  "--leading-2xl",
  "--weight-text",
  "--weight-label",
  "--weight-title",
  "--tracking-title",
  "--tracking-caps",
  "--space-half",
  "--space-1",
  "--space-2",
  "--space-3",
  "--space-4",
  "--space-5",
  "--space-6",
  "--pad-card",
  "--radius-xs",
  "--radius-sm",
  "--radius-control",
  "--radius-lg",
  "--radius-section",
];

let watching = false;

/** @returns {Record<string, Record<string, number>>} */
function keptHeights() {
  try {
    const kept = JSON.parse(localStorage.getItem(HEIGHTS_KEY) ?? "{}");
    return kept !== null && typeof kept === "object" ? kept : {};
  } catch {
    return {};
  }
}

const widthStep = (width) => String(Math.round(width / WIDTH_STEP) * WIDTH_STEP);

/** The height the page `pageId` took at about `width` in this browser, or null. */
function heightAt(pageId, width) {
  const height = keptHeights()[pageId]?.[widthStep(width)];
  return typeof height === "number" && Number.isFinite(height) ? height : null;
}

/** Keep the height the page `pageId` took at about `width`, for the next time it is shown. */
function keepHeight(pageId, width, height) {
  const kept = keptHeights();
  const step = widthStep(width);
  if (kept[pageId]?.[step] === height) {
    return;
  }
  const own = { ...(kept[pageId] ?? {}), [step]: height };
  delete kept[pageId];
  kept[pageId] = own;
  const pages = Object.keys(kept);
  for (const old of pages.slice(0, Math.max(0, pages.length - KEPT_PAGES))) {
    delete kept[old];
  }
  try {
    localStorage.setItem(HEIGHTS_KEY, JSON.stringify(kept));
  } catch {
    // A browser that keeps nothing (private, or full) shows the page all the same.
  }
}

/**
 * The theme on screen as a page takes it, `{ theme, styles: { variables } }`: every colour worked out for the scheme on
 * screen (a token of the UI can name a light and a dark value), the type and its leading, the spacing rhythm, the corners
 * and the two families of type.
 */
function context() {
  const probe = el("span", { hidden: true });
  document.body.append(probe);
  const variables = {};
  for (const [name, token] of COLOURS) {
    probe.style.color = `var(${token})`;
    variables[name] = getComputedStyle(probe).color;
  }
  probe.style.fontFamily = "var(--mono)";
  variables["--font-mono"] = getComputedStyle(probe).fontFamily;
  probe.remove();
  const root = getComputedStyle(document.documentElement);
  for (const name of LAYOUT) {
    const value = root.getPropertyValue(name).trim();
    if (value !== "") {
      variables[name] = value;
    }
  }
  // The page's own corner, which comes with the colours' block (THEME_VARIABLES of dotagent/agent/pages.py).
  variables["--radius"] = root.getPropertyValue("--radius").trim();
  variables["--font-sans"] = getComputedStyle(document.body).fontFamily;
  return { theme: shownScheme(), styles: { variables } };
}

// The phases of a pinch a page full screen tells the frame of (item 1056).
const ZOOM_PHASES = new Set(["start", "move", "end", "step"]);

/** Send the theme to the frame, with whether it shows its page full screen (MCP Apps' `displayMode`), where the page
 * passes a pinch to the viewer (item 1056). */
function sendTheme(frame, theme) {
  const displayMode = frame.dataset.full === "true" ? "fullscreen" : "inline";
  frame.contentWindow?.postMessage({ jsonrpc: "2.0", method: CONTEXT_CHANGED, params: { ...theme, displayMode } }, "*");
}

/** @returns {HTMLIFrameElement[]} */
function frames() {
  return [.../** @type {NodeListOf<HTMLIFrameElement>} */ (document.querySelectorAll("iframe.shown-page-frame"))];
}

/** Open `url`, a link the user clicked in the page of `frame`, in their browser; what kept it shut, or null. */
function openLink(frame, url) {
  let address;
  try {
    address = new URL(url);
  } catch {
    return t("pageframe.theLinkIsNotAn");
  }
  if (address.protocol !== "http:" && address.protocol !== "https:") {
    return t("pageframe.onlyWebAddressesAreOpened");
  }
  // A click in the frame counts here too, and leaves the frame with the focus: a page's script cannot open a link
  // without a click of the user's, nor with one the user made elsewhere on the page.
  if (navigator.userActivation?.isActive !== true || document.activeElement !== frame) {
    return t("pageframe.noClickOfTheUser");
  }
  window.open(address.href, "_blank", "noopener,noreferrer");
  return null;
}

/**
 * The words of a choice the user tapped in the page of `frame` (item 658), written into the message box for them to
 * send; what kept them out, or null. As for a link, only a click of the user's in the page counts, so a page's script
 * cannot write into the box on its own, nor with a click made elsewhere; and the box is only filled, never sent.
 */
function writeChoice(frame, params) {
  const parts = Array.isArray(params?.content) ? params.content : [];
  const text = parts
    .filter((part) => part?.type === "text" && typeof part.text === "string")
    .map((part) => part.text)
    .join("\n")
    .trim();
  if (text === "") {
    return t("pageframe.theChoiceHasNoWords");
  }
  if (navigator.userActivation?.isActive !== true || document.activeElement !== frame) {
    return t("pageframe.noClickOfTheUser");
  }
  // The page of the run takes it (it cancels the event) when it has a box to write in.
  const event = new CustomEvent(PAGE_ANSWER_EVENT, { cancelable: true, detail: { text: text.slice(0, ANSWER_CHARS) } });
  if (window.dispatchEvent(event)) {
    return t("pageframe.thereIsNoMessageBox");
  }
  // A choice made full screen is made: the dialog closes on the box.
  frame.closest("dialog")?.close();
  return null;
}

function onMessage(event) {
  const frame = frames().find((candidate) => candidate.contentWindow === event.source);
  const message = event.data;
  if (frame === undefined || message === null || typeof message !== "object" || message.jsonrpc !== "2.0") {
    return;
  }
  if (message.method === SIZE_CHANGED) {
    const height = message.params?.height;
    // The frame of a page full screen fills its dialog: the page scrolls in it.
    if (typeof height === "number" && Number.isFinite(height) && frame.dataset.full !== "true") {
      const fitted = Math.min(MAX_HEIGHT, Math.max(MIN_HEIGHT, Math.ceil(height)));
      frame.style.height = `${fitted}px`;
      const page = frame.dataset.page;
      if (page !== undefined) {
        clearTimeout(Number(frame.dataset.keeping ?? 0));
        frame.dataset.keeping = String(setTimeout(() => keepHeight(page, frame.clientWidth, fitted), SETTLED_MS));
      }
    }
    return;
  }
  if (message.method === ZOOM) {
    // A pinch on a page full screen, which the viewer zooms by (item 1056): numbers alone, from a frame full screen.
    const params = message.params;
    const sound =
      frame.dataset.full === "true" &&
      ZOOM_PHASES.has(params?.phase) &&
      [params.ratio, params.x, params.y].every((value) => typeof value === "number" && Number.isFinite(value)) &&
      params.ratio > 0;
    if (sound) {
      frame.dispatchEvent(new CustomEvent(ZOOM_EVENT, { detail: { phase: params.phase, ratio: params.ratio, x: params.x, y: params.y } }));
    }
    return;
  }
  if ((message.method === OPEN_LINK || message.method === MESSAGE) && (typeof message.id === "string" || typeof message.id === "number")) {
    const refused = message.method === OPEN_LINK ? openLink(frame, message.params?.url) : writeChoice(frame, message.params);
    const answer = refused === null ? { result: {} } : { error: { code: -32000, message: refused } };
    event.source.postMessage({ jsonrpc: "2.0", id: message.id, ...answer }, "*");
  }
}

/** Every page on screen takes the theme again when it changes: a look or a scheme picked, or the system's scheme. */
function watch() {
  watching = true;
  window.addEventListener("message", onMessage);
  let queued = false;
  const resend = () => {
    if (queued) {
      return;
    }
    queued = true;
    requestAnimationFrame(() => {
      queued = false;
      const shown = frames();
      if (shown.length > 0) {
        const theme = context();
        for (const frame of shown) {
          sendTheme(frame, theme);
        }
      }
    });
  };
  new MutationObserver(resend).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme", "data-scheme", "style"] });
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", resend);
}

/** Where the daemon serves the page `pageId` (a shown page, or a revision of a saved output). */
const pagePath = (pageId) => `/pages/${encodeURIComponent(pageId)}`;

/** The address of the page at `address` in the theme on screen. */
function themed(address) {
  return `${address}#dot-theme=${encodeURIComponent(JSON.stringify(context()))}`;
}

/**
 * The frame of the page `pageId` at `address`, sent the theme on screen when it loads. A page that loads another in its
 * place (a script or a refresh of its own) shows what the run did not write, so `onLeft(frame)` takes its frame away. A
 * frame moved in the document loads again too, so the card never moves it. `full` is the frame of the full-screen
 * dialog, which fills it.
 */
function pageFrame(pageId, address, title, onLeft, full = false) {
  const frame = el("iframe", { class: "shown-page-frame", src: themed(address), sandbox: "allow-scripts", title, loading: full ? "eager" : "lazy", referrerpolicy: "no-referrer" });
  if (full) {
    frame.dataset.full = "true";
  } else {
    frame.dataset.page = pageId;
  }
  let loads = 0;
  frame.addEventListener("load", () => {
    loads += 1;
    if (loads === 1) {
      // A frame that loads after a change of the theme is sent the theme on screen.
      sendTheme(frame, context());
      return;
    }
    onLeft(frame);
  });
  return frame;
}

/**
 * The page full screen (items 651 and 1056), in the viewer, which covers the screen and zooms: Escape or its Close
 * closes it, and a page that loads another in its place closes it too. `makeTools(show)`, when given, makes what stands
 * in the viewer's head (a saved output's revisions, item 2868), where `show(pageId)` shows another page in the same
 * frame, which the frame loading is no page leaving.
 */
export function showFull(pageId, title, opener, makeTools = null) {
  let dialog = null;
  let switching = false;
  const frame = pageFrame(
    pageId,
    pagePath(pageId),
    title,
    () => {
      if (switching) {
        switching = false;
        return;
      }
      dialog?.close();
    },
    true,
  );
  const show = (next) => {
    switching = true;
    frame.src = themed(pagePath(next));
  };
  dialog = openViewer({ title, content: frame, page: true, tools: makeTools === null ? null : makeTools(show), onClose: () => opener.focus() });
  return dialog;
}

/**
 * Save over the corner of a page (item 2867): keeps it in Saved, where Dot's later updates of it become revisions; once
 * saved it leads to the list. A page already saved shows so as the list says it.
 */
function saveTool(pageId) {
  const button = el("button", { class: "shown-page-tool shown-page-save", type: "button" }, icon("bookmark"));
  const paint = (saved) => {
    const label = saved ? t("pageframe.saved") : t("pageframe.save");
    button.dataset.saved = String(saved);
    button.setAttribute("aria-pressed", String(saved));
    button.setAttribute("aria-label", label);
    button.title = label;
  };
  paint(false);
  void isSaved(pageId).then(paint);
  button.addEventListener("click", () => {
    if (button.dataset.saved === "true") {
      location.hash = "#/saved";
      return;
    }
    void attempt(async () => {
      await savePage(pageId);
      paint(true);
      toast("ok", t("pageframe.savedToast"));
    });
  });
  return button;
}

/**
 * The page `pageId` that a run showed, as part of the answer (item 651): the page in its frame, as tall as it was
 * the last time this browser showed it at this width, and over its corner Full screen and Open in the browser.
 */
export function pageCard(pageId, title) {
  if (!watching) {
    watch();
  }
  const address = pagePath(pageId);
  const show = () => {
    const frame = pageFrame(pageId, address, title, (shown) => {
      const again = el("button", { class: "btn sm ghost", type: "button" }, t("pageframe.showItAgain"));
      const left = el("div", { class: "shown-page-left" }, el("span", null, t("pageframe.thePageLoadedAnotherPage")), again);
      again.addEventListener("click", () => left.replaceWith(show()));
      shown.replaceWith(left);
    });
    // The width the card will have is the conversation's; its height is the one the page took there before.
    requestAnimationFrame(() => {
      const known = heightAt(pageId, card.clientWidth);
      if (known !== null && frame.isConnected && frame.style.height === "") {
        frame.style.height = `${known}px`;
      }
    });
    return frame;
  };
  const full = el("button", { class: "shown-page-tool", type: "button", "aria-label": t("pageframe.fullScreen"), title: t("pageframe.fullScreen") }, icon("maximize"));
  full.addEventListener("click", () => showFull(pageId, title, full));
  const open = el(
    "a",
    { class: "shown-page-tool shown-page-open", href: address, target: "_blank", rel: "noopener noreferrer", "aria-label": t("pageframe.openInYourBrowser"), title: t("pageframe.openInYourBrowser") },
    icon("external"),
  );
  open.addEventListener("click", () => {
    open.href = themed(address);
  });
  const card = el("figure", { class: "shown-page", "aria-label": title }, show(), el("div", { class: "shown-page-tools" }, saveTool(pageId), full, open));
  return card;
}
