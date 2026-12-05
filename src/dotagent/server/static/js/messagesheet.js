/**
 * A message's sheet (items 1064 and 2449): on a screen with no pointer to rest a message shows no buttons under it, only
 * the reactions that stand on it, and holding it opens its sheet over the conversation, which dims and blurs: the
 * message itself stands sharp where it was, the reactions float over it, a press of one putting it on the message or
 * taking it back, and its menu sits under it, on top when it was sent and how long its work took, then what the message
 * can do, one row each, in the phone's order: quote it, copy it, select its text, read it aloud, edit from here,
 * open its task. Each row
 * presses the foot's own button, which a touch screen does not show, so the sheet does what the foot does.
 *
 * Its states are explicit: the hold (`idle`, then `pressing` from a touch until it is held, moved or let go) and the
 * sheet, open or not, one at a time. */
import { copyText, el } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { focusPlacement } from "./messagefocus.js";
import { REACTIONS, reactionsOf } from "./reactions.js";
import { toast } from "./ui.js";

// How long a touch rests on a message before it is a hold, and how far it may move meanwhile.
const HOLD_MS = 450;
const SLOP_PX = 10;
// How long after a hold is let go its click, if the browser sends one, is the sheet's.
const AFTER_HOLD_MS = 400;
// What can be held: your message, an answer, and what Dot said between steps, live and in an earlier turn.
const HOLDABLE = ".user-message, article.answer, .bubble.say, .turn-say";
// The foot of each, which holds its buttons.
const FOOT = ":scope > :is(.message-foot, .answer-foot, .say-foot)";
// The body whose text "Select text" selects.
const BODY = ":scope > .bubble.user > .prose, :scope > .prose";
// A screen with no pointer to rest, whose messages show no buttons (app.css): a long press there is the sheet's alone.
const NO_HOVER = window.matchMedia("(hover: none)");

/** The rows of what a message's `foot` can do: its buttons but the reactions', and its links, in the foot's order. */
function actionsOf(foot) {
  return [...foot.querySelectorAll(":scope > button, :scope > a")].filter(
    (node) => !node.classList.contains("react-button") && !node.closest(".reaction-chips"),
  );
}

function row(glyph, label, act) {
  return el("button", { class: "sheet-action", type: "button", onclick: act }, glyph, el("span", null, label));
}

/** Select the text of `container`'s message, which a touch screen otherwise keeps from a hold (app.css). */
function selectText(container) {
  const body = container.querySelector(BODY);
  if (body === null) {
    return;
  }
  container.classList.add("selecting");
  const range = document.createRange();
  range.selectNodeContents(body);
  const selection = window.getSelection();
  selection?.removeAllRanges();
  selection?.addRange(range);
  // The text is held selectable until the selection leaves it.
  const leave = () => {
    if (!selection || selection.isCollapsed || !body.contains(selection.anchorNode)) {
      container.classList.remove("selecting");
      document.removeEventListener("selectionchange", leave);
    }
  };
  setTimeout(() => document.addEventListener("selectionchange", leave), 0);
}

/** A still copy of the message `container` for its sheet: its words and files as drawn, without its foot, ids or anything
 * that takes a press; the screen reader reads the message itself, not the copy. */
function stillCopy(container) {
  const copy = /** @type {HTMLElement} */ (container.cloneNode(true));
  for (const node of copy.querySelectorAll(":scope > :is(.message-foot, .answer-foot, .say-foot), .reaction-chips")) {
    node.remove();
  }
  for (const node of [copy, ...copy.querySelectorAll("[id]")]) {
    node.removeAttribute("id");
  }
  copy.classList.remove("selecting");
  copy.removeAttribute("tabindex");
  return el("div", { class: "sheet-preview", "aria-hidden": "true", inert: true }, copy);
}

/**
 * Open the sheet of the message `container` (item 2449): the conversation dims and blurs behind it, the message stands
 * sharp where it was, its reactions float over it, with a "more" button that lists what each does, and its menu sits
 * under it. The focus goes back to the message as the sheet closes.
 */
function openMessageSheet(container) {
  const foot = container.querySelector(FOOT);
  const when = foot?.querySelector("time.message-time");
  const facts = [
    when === null || when === undefined ? "" : when.title || when.textContent || "",
    ...[...(foot?.querySelectorAll(".answer-facts > span") ?? [])].map((node) => node.textContent ?? ""),
  ].filter((part) => part !== "");
  const button = foot?.querySelector(".react-button");
  const reacting = button ? reactionsOf(button) : undefined;
  const mine = container.classList.contains("user-message");
  const dialog = el("dialog", { class: `message-sheet message-focus${mine ? " mine" : ""}`, "aria-label": t("sheet.actions"), tabindex: "-1" });
  const close = () => dialog.close();
  // A foot kept back everywhere (your message while its turn's run works: its Edit from here would be refused) lends
  // the sheet none of its controls (the pre-push review).
  const actions = foot && getComputedStyle(foot).display !== "none" ? actionsOf(foot) : [];
  const rows = [
    ...actions.map((node) => {
      const label = node.getAttribute("aria-label") || node.textContent?.trim() || "";
      const glyph = node.querySelector("svg")?.cloneNode(true) ?? icon(node.tagName === "A" ? "external" : "ellipsis");
      // The foot's own control does the work, inside this press, so that a copy is still the owner's gesture.
      return row(glyph, label, () => {
        node.click();
        close();
      });
    }),
  ];
  const body = container.querySelector(BODY);
  // A message whose foot lends no control (what Dot said between steps, or your message while its run works) is still
  // copied from here: the selection a hold would make is kept off a touch screen (app.css), so this is the way to copy
  // it (item 1226).
  if (body !== null && actions.length === 0) {
    rows.push(
      row(icon("copy"), t("sheet.copy"), () => {
        // The copy starts inside this press, so that it is still the owner's gesture.
        // biome-ignore lint/performance/useDomNodeTextContent: the copy keeps the line breaks the owner sees, which textContent drops
        copyText(body.innerText.trim()).then(
          () => toast("ok", t("code.copied")),
          (error) => toast("error", t("messagesheet.couldNotCopyMessage", { message: error.message })),
        );
        close();
      }),
    );
  }
  if (body !== null) {
    // The phone's menu puts Select text after Quote and Copy. A message with both gets it third; one with a single
    // action gets it after that action.
    const at = rows.length >= 2 ? 2 : Math.min(1, rows.length);
    rows.splice(
      at,
      0,
      row(icon("textCursor"), t("sheet.selectText"), () => {
        close();
        selectText(container);
      }),
    );
  }
  const actionList = rows.length === 0 ? null : el("div", { class: "sheet-actions" }, ...rows);
  const box = el("div", { class: "sheet-box" }, facts.length === 0 ? null : el("div", { class: "sheet-facts" }, facts.join(" · ")), actionList);
  const pick = (id) => {
    reacting?.pick(id);
    close();
  };
  // "More" puts the reactions with what each does in the menu's place, and back.
  const more =
    reacting === undefined
      ? null
      : el(
          "button",
          {
            class: "sheet-reaction-more",
            type: "button",
            title: t("sheet.whatReactionsDo"),
            "aria-label": t("sheet.whatReactionsDo"),
            "aria-expanded": "false",
            onclick: () => {
              const open = more?.getAttribute("aria-expanded") !== "true";
              more?.setAttribute("aria-expanded", String(open));
              const list = open
                ? el(
                    "div",
                    { class: "sheet-actions sheet-meanings" },
                    ...REACTIONS.map((reaction) =>
                      el(
                        "button",
                        { class: "sheet-action", type: "button", "aria-pressed": String(reacting.has(reaction.id)), onclick: () => pick(reaction.id) },
                        el("span", { class: "sheet-emoji", "aria-hidden": "true" }, reaction.symbol),
                        el("span", null, reaction.label),
                      ),
                    ),
                  )
                : actionList;
              box.replaceChildren(...[facts.length === 0 || open ? null : el("div", { class: "sheet-facts" }, facts.join(" · ")), list].filter((part) => part !== null));
              // A message with no menu of its own has no box in the group until its meanings are shown (the review).
              if (box.childElementCount === 0) {
                box.remove();
              } else if (!stack.contains(box)) {
                stack.append(box);
              }
              place();
            },
          },
          icon("smilePlus"),
        );
  const reactionRow =
    reacting === undefined
      ? null
      : el(
          "div",
          { class: "sheet-reactions", role: "group", "aria-label": t("sheet.react") },
          ...REACTIONS.map((reaction) =>
            el(
              "button",
              {
                class: "sheet-reaction",
                type: "button",
                title: reaction.label,
                "aria-label": reaction.label,
                "aria-pressed": String(reacting.has(reaction.id)),
                onclick: () => pick(reaction.id),
              },
              el("span", { "aria-hidden": "true" }, reaction.symbol),
            ),
          ),
          more,
        );
  const preview = stillCopy(container);
  const stack = el("div", { class: "sheet-stack" }, reactionRow, preview, box.childElementCount === 0 ? null : box);
  dialog.append(stack);
  const held = container.getBoundingClientRect();
  // The group spans the message's side of the screen: from its left edge for Dot's, to its right edge for yours, so a
  // short message keeps a menu of a readable width.
  const edge = 12;
  stack.style.left = `${mine ? edge : Math.max(edge, held.left)}px`;
  stack.style.right = `${mine ? Math.max(edge, window.innerWidth - held.right) : edge}px`;
  preview.style.width = `${Math.min(held.width, window.innerWidth - 2 * edge)}px`;
  /** Put the group where the message stood, moved as little as the screen needs. */
  function place() {
    const seen = window.visualViewport;
    const viewTop = (seen?.offsetTop ?? 0) + edge;
    const viewBottom = (seen?.offsetTop ?? 0) + (seen?.height ?? window.innerHeight) - edge;
    const gap = 8;
    const spot = focusPlacement({
      top: held.top,
      height: held.height,
      bar: reactionRow?.offsetHeight ?? 0,
      menu: stack.contains(box) ? box.offsetHeight : 0,
      gap,
      viewTop,
      viewBottom,
    });
    preview.style.height = `${spot.messageHeight}px`;
    preview.classList.toggle("cut", spot.messageHeight < held.height - 1);
    stack.style.top = `${spot.top}px`;
  }
  // A press on the dim around the group closes it.
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog || event.target === stack) {
      close();
    }
  });
  dialog.addEventListener("close", () => {
    dialog.remove();
    // The focus goes back to the message, which takes it for that alone.
    if (!container.hasAttribute("tabindex")) {
      container.setAttribute("tabindex", "-1");
    }
    container.focus({ preventScroll: true });
  });
  document.body.append(dialog);
  dialog.showModal();
  place();
  // The sheet itself takes the focus, not its first reaction, which would stand ringed as if chosen.
  dialog.focus();
  return dialog;
}

/**
 * Open a message's sheet when it is held on a touch screen, from anywhere under `root`; a hold's own end (the click
 * and the browser's menu after it) does nothing else.
 * @param {Document | HTMLElement} root
 */
export function listenForHolds(root) {
  /** @type {"idle" | "pressing"} */
  let state = "idle";
  let timer = 0;
  let start = { x: 0, y: 0 };
  // Whether the touch at work became a hold, and until when a click is its end (iOS sends none after a hold, Chrome on
  // Android one): the time, not a flag left up, so that no later press is taken for it.
  let held = false;
  let swallowUntil = 0;

  const cancel = () => {
    clearTimeout(timer);
    state = "idle";
  };
  const letGo = () => {
    cancel();
    if (held) {
      held = false;
      swallowUntil = Date.now() + AFTER_HOLD_MS;
    }
  };

  root.addEventListener("pointerdown", (event) => {
    // A new touch is no hold's end: its click is its own.
    swallowUntil = 0;
    const pointer = /** @type {PointerEvent} */ (event);
    const target = /** @type {Element} */ (pointer.target);
    const container = target instanceof Element ? target.closest(HOLDABLE) : null;
    // A finger holds, where no pointer can rest; a mouse or a trackpad has the buttons that show where it rests, and on a
    // screen that has one too the hold stays the browser's (its selection and menu are not kept off there, app.css).
    if (!NO_HOVER.matches || pointer.pointerType !== "touch" || container === null || target.closest("button, a, input, textarea, select, summary, .code-block")) {
      return;
    }
    if (container.classList.contains("selecting")) {
      return;
    }
    state = "pressing";
    held = false;
    start = { x: pointer.clientX, y: pointer.clientY };
    timer = window.setTimeout(() => {
      if (state !== "pressing") {
        return;
      }
      state = "idle";
      held = true;
      openMessageSheet(/** @type {HTMLElement} */ (container));
    }, HOLD_MS);
  });
  root.addEventListener("pointermove", (event) => {
    const pointer = /** @type {PointerEvent} */ (event);
    if (state === "pressing" && Math.hypot(pointer.clientX - start.x, pointer.clientY - start.y) > SLOP_PX) {
      cancel();
    }
  });
  root.addEventListener("pointerup", letGo);
  root.addEventListener("pointercancel", letGo);
  root.addEventListener("scroll", cancel, { capture: true, passive: true });
  // The click a hold ends with, and the browser's own menu of a long press, are the sheet's.
  root.addEventListener(
    "click",
    (event) => {
      const target = event.target;
      if (Date.now() < swallowUntil && !(target instanceof Element && target.closest(".message-sheet"))) {
        swallowUntil = 0;
        event.preventDefault();
        event.stopPropagation();
      }
    },
    true,
  );
  root.addEventListener("contextmenu", (event) => {
    const target = event.target;
    // A link keeps the browser's own menu of a long press.
    if (NO_HOVER.matches && target instanceof Element && target.closest(HOLDABLE) !== null && !target.closest(".selecting, a")) {
      event.preventDefault();
    }
  });
}
