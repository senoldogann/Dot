// The bots and group chats of the sidebar, in the same order as the phone's home: every row with its drawn face (never two letters) and its name, and the unread dot
// (the owner's ask of 2026-12-08: a row shows only the icon, the name and the dot; where a bot stands is its face's, and its row's name for a screen reader). A bot's row
// opens its conversation, a group chat's its page; a group chat's row says where it stands as a bot's does (item 2277).
// What each row says is `sidebotwords.js`'s (pure). Each row has its menu (item 2326), as a chat's row does: a
// right-click, a finger's hold, the context-menu key and the button at its right open it (`withMenu`).

import { el } from "./dom.js";
import { actorFace, liven } from "./actors.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { closeMenu, menuOpenedBy, openMenu, openOnHold } from "./menu.js";

/** A bot's face for its row: living while one of its chats works, still otherwise. */
function botFace(entry) {
  const face = actorFace(entry.id, entry.state === "working" ? "working" : entry.state === "needs" ? "waiting" : "idle", entry.look);
  if (entry.state === "working") {
    liven(face, true, entry.id);
  }
  return el("span", { class: "side-bot-face", "aria-hidden": "true" }, face);
}

/**
 * What a bot's or a group chat's row says to a screen reader, now that it shows its name alone: the name, where it stands
 * (Needs you, Working…) and whether one of its chats is unread.
 * @param {{ name: string, state: "needs" | "working" | "rest", unread: boolean }} entry
 */
function rowName(entry) {
  const facts = [entry.state === "needs" ? t("side.needsYou") : entry.state === "working" ? t("side.workingNow") : "", entry.unread ? t("side.unread") : ""].filter((fact) => fact !== "");
  return facts.length === 0 ? entry.name : `${entry.name} (${facts.join(", ")})`;
}

/** What stands at a row's right: the time of its newest chat (`ageSlot`, the list's own) and the unread dot; null for neither. */
function rowMeta(entry, ageSlot) {
  const time = entry.orderAt > 0 ? ageSlot(entry.orderAt) : null;
  const dot = entry.unread ? el("span", { class: "side-bot-unread", title: t("side.unread") }) : null;
  return time === null && dot === null ? null : el("span", { class: "side-bot-meta" }, time, dot);
}

/**
 * A bot's row: its face and its name, and at its right the time of its newest chat and the unread dot. `current` marks
 * the bot whose chat is open; `open` goes to its conversation.
 * @param {import("./sidebotwords.js").BotEntry} entry
 * @param {(ts: number) => HTMLElement} ageSlot
 * @param {boolean} current
 * @param {() => void} open
 */
export function botRow(entry, ageSlot, current, open) {
  const button = el(
    "button",
    { class: "side-bot", type: "button", dataset: { bot: entry.id, state: entry.state }, "aria-label": rowName(entry), onclick: open },
    botFace(entry),
    el("span", { class: "side-bot-words" }, el("span", { class: "side-bot-name" }, entry.name)),
    rowMeta(entry, ageSlot),
  );
  if (current) {
    button.setAttribute("aria-current", "page");
  }
  return button;
}

/**
 * A group chat's row: two of its bots' faces in one square (living while one of its chats works), its name, the time of
 * its newest chat and the unread dot; it leads to its page (`href`).
 * @param {import("./sidebotwords.js").TeamEntry} entry
 * @param {(ts: number) => HTMLElement} ageSlot
 * @param {boolean} current
 * @param {() => void} onNavigate
 */
export function teamRow(entry, ageSlot, current, onNavigate) {
  const faceState = entry.state === "working" ? "working" : entry.state === "needs" ? "waiting" : "idle";
  const drawn = entry.members.length === 0 ? [{ id: entry.id, look: null }] : entry.members;
  const faces = el(
    "span",
    { class: "side-team-faces", "aria-hidden": "true", dataset: { count: String(drawn.length) } },
    ...drawn.map((bot) => {
      const face = actorFace(bot.id, faceState, bot.look);
      if (entry.state === "working") {
        liven(face, true, bot.id);
      }
      return face;
    }),
  );
  const link = el(
    "a",
    { class: "side-bot side-team", href: `#/teams/${entry.id}`, dataset: { team: entry.id, state: entry.state }, "aria-label": rowName(entry), onclick: onNavigate },
    faces,
    el("span", { class: "side-bot-words" }, el("span", { class: "side-bot-name" }, entry.name)),
    rowMeta(entry, ageSlot),
  );
  if (current) {
    link.setAttribute("aria-current", "page");
  }
  return link;
}

/**
 * A bot's or a group chat's row with its menu (item 2326), as a chat's row has one (sidebar.js `chatRow`): its button
 * at the right, shown where the pointer rests or the focus is, and on a touch screen left to a screen reader (a hold
 * opens the menu there, as the phone's home does); a right-click, a finger's hold and the context-menu key open it too.
 * `items` is read as the menu opens; a row with no choice now (Dot with nothing unread) opens none. `fresh`, when given,
 * is waited for before `items` is read, so that a menu built from what a reading gave opens with what is true now: a
 * group's Start fresh is there when its main chat is, and a run's events may not have come yet to say so. The reading
 * may draw the rows anew, and a menu left to a row that is gone closes at the next paint: `fresh` gives the row now
 * standing in its place, the menu's own.
 * @param {HTMLElement} row
 * @param {string} name
 * @param {() => Array<import("./menu.js").MenuEntry>} items
 * @param {() => Promise<HTMLElement | null | undefined | void>} [fresh]
 */
export function withMenu(row, name, items, fresh) {
  const more = el(
    "button",
    {
      class: "side-more",
      type: "button",
      title: t("sidebar.more"),
      // Not "More for …": an agent's card on its page names its own menu so (item 2348), and two buttons of one name
      // left a screen reader, and a test, to find the wrong one first.
      "aria-label": t("sidebar.actionsFor", { title: name }),
      "aria-haspopup": "menu",
      "aria-expanded": "false",
    },
    icon("ellipsis"),
  );
  // A menu the row opened has no `button`: `openMenu` takes only one left out (`undefined`) as none.
  /** @param {{ at: { x: number, y: number }, back: HTMLElement, button?: HTMLElement }} where */
  /**
   * @param {{ at: { x: number, y: number }, back: HTMLElement, button?: HTMLElement }} where
   * @param {HTMLElement | null | undefined | void} [standing]
   */
  const show = (where, standing) => {
    const choices = items();
    if (choices.length === 0) {
      return false;
    }
    openMenu({ label: name, items: choices, ...where, ...(standing ? { back: standing } : {}) });
    return true;
  };
  const open = (where) => {
    if (fresh === undefined) {
      return show(where);
    }
    // The menu opens once the reading ends, whether or not it gave: a row with a reading has a choice whatever it says.
    void fresh().then(
      (standing) => show(where, standing),
      () => show(where),
    );
    return true;
  };
  more.addEventListener("click", () => {
    if (menuOpenedBy(more)) {
      closeMenu();
      return;
    }
    const box = more.getBoundingClientRect();
    open({ at: { x: box.left, y: box.bottom + 4 }, back: more, button: more });
  });
  row.addEventListener("keydown", (event) => {
    if (event.key === "ContextMenu" || (event.key === "F10" && event.shiftKey)) {
      event.preventDefault();
      const box = row.getBoundingClientRect();
      open({ at: { x: box.left + 16, y: box.bottom }, back: row });
    }
  });
  const wrapper = el("div", { class: "side-bot-row" }, row, more);
  openOnHold(wrapper, () => ({ label: name, items: items(), back: row }));
  wrapper.addEventListener("contextmenu", (event) => {
    if (open({ at: { x: event.clientX, y: event.clientY }, back: row })) {
      event.preventDefault();
    }
  });
  return wrapper;
}
