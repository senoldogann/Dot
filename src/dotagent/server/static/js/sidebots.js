// The bots at the head of the sidebar (item 2256), as the phone's home lists them: Dot first, then the owner's group
// chats, then each bot, every row with its drawn face (never two letters), its name, where it stands in one line
// (Needs you, Working…, else its newest chat's last words) and the age of that chat, with the unread dot. A bot's row
// opens its conversation, a group chat's its page; a group chat's row says where it stands as a bot's does (item 2277).
// What each row says is `sidebotwords.js`'s (pure).

import { el } from "./dom.js";
import { actorFace, liven } from "./actors.js";
import { t } from "./i18n.js";

/** A bot's face for its row: living while one of its chats works, still otherwise. */
function botFace(entry) {
  const face = actorFace(entry.id, entry.state === "working" ? "working" : entry.state === "needs" ? "waiting" : "idle", entry.look);
  if (entry.state === "working") {
    liven(face, true, entry.id);
  }
  return el("span", { class: "side-bot-face", "aria-hidden": "true" }, face);
}

/**
 * A bot's row: its face, its name and its line, and at its right the age of its newest chat (`age`, the list's own
 * words) and the unread dot. `current` marks the bot whose chat is open; `open` goes to its conversation.
 * @param {import("./sidebotwords.js").BotEntry} entry
 * @param {(ts: number) => HTMLElement} ageSlot
 * @param {boolean} current
 * @param {() => void} open
 */
export function botRow(entry, ageSlot, current, open) {
  const right = el(
    "span",
    { class: "side-bot-meta" },
    entry.at === null ? null : ageSlot(entry.at),
    entry.unread ? el("span", { class: "side-bot-unread", title: t("side.unread") }) : null,
  );
  const button = el(
    "button",
    { class: "side-bot", type: "button", dataset: { bot: entry.id, state: entry.state }, onclick: open },
    botFace(entry),
    el("span", { class: "side-bot-words" }, el("span", { class: "side-bot-name" }, entry.name), el("span", { class: "side-bot-line" }, entry.line)),
    right,
  );
  if (current) {
    button.setAttribute("aria-current", "page");
  }
  return button;
}

/**
 * A group chat's row: two of its bots' faces in one square (living while one of its chats works), its name, where it
 * stands, the age of its newest chat and the unread dot; it leads to its page (`href`).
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
    { class: "side-bot side-team", href: `#/teams/${entry.id}`, dataset: { team: entry.id, state: entry.state }, onclick: onNavigate },
    faces,
    el("span", { class: "side-bot-words" }, el("span", { class: "side-bot-name" }, entry.name), el("span", { class: "side-bot-line" }, entry.line)),
    el(
      "span",
      { class: "side-bot-meta" },
      entry.at === null ? null : ageSlot(entry.at),
      entry.unread ? el("span", { class: "side-bot-unread", title: t("side.unread") }) : null,
    ),
  );
  if (current) {
    link.setAttribute("aria-current", "page");
  }
  return link;
}
