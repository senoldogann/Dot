// The bots of the sidebar (item 2256), as the phone's home lists them: Dot first, then the owner's group chats, then each
// bot, every row one line (item 2701): its drawn face (never two letters), its name and, at its right, one quiet thing
// (`trailing`: Needs you, the live mark while it works, else the age of its newest chat) with the unread dot. Where it
// stands in words (Needs you, Working…, else its newest chat's last words) is the row's tooltip and its name for a
// screen reader. A bot's row opens its conversation, a group chat's its page (item 2277).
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

/** What a row is called for a screen reader, which starts with the name it shows: the name, where it stands, unread. */
function rowName(entry) {
  return [entry.name, entry.line, entry.unread ? t("side.unread") : ""].filter((part) => part !== "").join(", ");
}

/** The right of a row: its one quiet thing (`trailing(entry)`) and the unread dot. */
function rowMeta(entry, trailing) {
  return el("span", { class: "side-bot-meta" }, trailing(entry), entry.unread ? el("span", { class: "side-bot-unread" }) : null);
}

/**
 * A bot's row: its face and its name on one line, at its right `trailing(entry)` and the unread dot. `current` marks the
 * bot whose chat is open; `open` goes to its conversation.
 * @param {import("./sidebotwords.js").BotEntry} entry
 * @param {(entry: { state: string, at: number | null }) => HTMLElement | null} trailing
 * @param {boolean} current
 * @param {() => void} open
 */
export function botRow(entry, trailing, current, open) {
  const button = el(
    "button",
    { class: "side-bot", type: "button", title: entry.line, "aria-label": rowName(entry), dataset: { bot: entry.id, state: entry.state }, onclick: open },
    botFace(entry),
    el("span", { class: "side-bot-name" }, entry.name),
    rowMeta(entry, trailing),
  );
  if (current) {
    button.setAttribute("aria-current", "page");
  }
  return button;
}

/**
 * A group chat's row: two of its bots' faces in one square (living while one of its chats works), its name, at its
 * right `trailing(entry)` and the unread dot; it leads to its page.
 * @param {import("./sidebotwords.js").TeamEntry} entry
 * @param {(entry: { state: string, at: number | null }) => HTMLElement | null} trailing
 * @param {boolean} current
 * @param {() => void} onNavigate
 */
export function teamRow(entry, trailing, current, onNavigate) {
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
    {
      class: "side-bot side-team",
      href: `#/teams/${entry.id}`,
      title: entry.line,
      "aria-label": rowName(entry),
      dataset: { team: entry.id, state: entry.state },
      onclick: onNavigate,
    },
    faces,
    el("span", { class: "side-bot-name" }, entry.name),
    rowMeta(entry, trailing),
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
 * `items` is read as the menu opens; a row with no choice now (Dot with nothing unread) opens none.
 * @param {HTMLElement} row
 * @param {string} name
 * @param {() => Array<import("./menu.js").MenuEntry>} items
 */
export function withMenu(row, name, items) {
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
  const open = (where) => {
    const choices = items();
    if (choices.length === 0) {
      return false;
    }
    openMenu({ label: name, items: choices, ...where });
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
