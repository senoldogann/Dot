// What the Chats sheet over a phone's composer says (item 2722), from what the page reads of the chats (`GET
// /threads/view`): the chats of the bot (or the team) the open chat is with, how each stands, in which order, and how
// many of the others want a look. The phone's `botChatRows` (DotEngine) says the same. Pure, so that Node reads it; the
// controller that reads the chats is botchats.js.

import { t } from "./i18n.js";
import { chatsAlike, hasUnread, WORKING } from "./sidebotwords.js";

// What the owner holds no conversation in: the chats a bot's own work opens (as DotEngine's `isConversation`).
const WORK_SOURCES = new Set(["initiative", "schedule", "team", "review"]);
// The order the stands are listed in: what waits on the owner, what works, what is unread, the rest.
const RANK = { needs: 0, working: 1, unread: 2, rest: 3 };

/**
 * @typedef {"needs" | "working" | "unread" | "rest"} ChatStand
 * @typedef {{ id: string, latest_run_id: string, title: string, source: string, latest_status: string, unread: boolean,
 *   unread_tasks?: string[], updated_at: number, hidden_at?: number | null, actor_id?: string | null, team?: { id: string } | null }} ChatSummary
 * @typedef {{ summary: ChatSummary, asks: number }} ChatRow a row of `GET /threads/view`
 * @typedef {{ id: string, runId: string, title: string, stand: ChatStand, current: boolean }} BotChatRow
 */

/**
 * How a chat stands (pure): what waits on the owner, what works, else whether it holds words not read yet.
 * @param {ChatRow} row
 * @returns {ChatStand}
 */
export function chatStand(row) {
  if (row.asks > 0 || row.summary.latest_status === "blocked") {
    return "needs";
  }
  if (WORKING.has(row.summary.latest_status)) {
    return "working";
  }
  // A task's unread is its chat's (item 2756): no list holds a lane.
  return hasUnread(row.summary) ? "unread" : "rest";
}

/**
 * The chats the sheet lists while the chat `open` is on screen (pure): every conversation of the bot (or the team) it is
 * with that is not hidden, a chat of its own work while an ask waits in it (item 2756), and the open one whatever it is; those that wait on the owner or work first, then the unread,
 * then the rest, each part by its latest move first. Empty when `open` is not among the rows.
 * @param {ChatRow[]} rows
 * @param {string} open
 * @returns {BotChatRow[]}
 */
export function botChatRows(rows, open) {
  const here = rows.find((row) => row.summary.id === open);
  if (here === undefined) {
    return [];
  }
  const own = new Map(rows.map((row) => [row.summary.id, row]));
  return chatsAlike(
    here.summary,
    rows.map((row) => row.summary),
  )
    // A chat of the bot's own work stands among them while an ask waits in it (item 2756), as the phone's sheet lists it.
    .filter(
      (summary) =>
        summary.id === open || (own.get(summary.id)?.asks ?? 0) > 0 || (!WORK_SOURCES.has(summary.source) && (summary.hidden_at ?? null) === null),
    )
    .map((summary) => ({ summary, stand: chatStand(/** @type {ChatRow} */ (own.get(summary.id))) }))
    .sort((one, other) => RANK[one.stand] - RANK[other.stand] || other.summary.updated_at - one.summary.updated_at || (one.summary.id < other.summary.id ? 1 : -1))
    .map(({ summary, stand }) => ({ id: summary.id, runId: summary.latest_run_id, title: summary.title, stand, current: summary.id === open }));
}

/**
 * How many of the other chats work, wait on the owner or are unread (pure): what the Chats segment counts.
 * @param {BotChatRow[]} chats
 * @returns {number}
 */
export function otherChatsAttention(chats) {
  return chats.filter((chat) => !chat.current && chat.stand !== "rest").length;
}

/**
 * The words of how a chat stands; null for one at rest.
 * @param {ChatStand} stand
 * @returns {string | null}
 */
export function standWords(stand) {
  switch (stand) {
    case "needs":
      return t("tasks.waits");
    case "working":
      return t("tasks.working");
    case "unread":
      return t("dock.chatUnread");
    case "rest":
      return null;
  }
}
