// What a chat's row says it waits on that is not the owner (item 2010, as DotNext's rows say it, item 1920): pure, so
// that it runs under Node without a page; sidebar.js draws it.

import { t, tCount } from "./i18n.js";

/** The statuses of a run at work, as the sidebar reads them. */
const WORKING = new Set(["queued", "running", "ending"]);
/** How much of what works in the background a row says: the line is cut by the sheet, its name for a screen reader here. */
const WHAT_CHARS = 80;

/**
 * What a chat waits on, in words for its last line, or null: while its run waits on its helpers "Waiting for 2 helpers…",
 * which the row draws shimmering as the work does (`live`); while the chat rests and something still works for it (a
 * helper let go, a command in the background, its loop: `background`, from `GET /threads/view`) "Waiting · <the first
 * of them>", quiet. A daemon from before sends neither.
 * @param {{ latest_status: string, helpers?: number, background?: Array<{ title: string }> }} chat
 * @returns {{ words: string, live: boolean } | null}
 */
export function waitsOn(chat) {
  const helpers = chat.helpers ?? 0;
  if (WORKING.has(chat.latest_status) && helpers > 0) {
    return { words: tCount(helpers, "side.waitingOnHelper", "side.waitingOnHelpers"), live: true };
  }
  const first = (chat.background ?? [])[0];
  if (!WORKING.has(chat.latest_status) && first !== undefined) {
    const what = first.title.length > WHAT_CHARS ? `${first.title.slice(0, WHAT_CHARS - 1)}…` : first.title;
    return { words: t("side.waitingOn", { what }), live: false };
  }
  return null;
}

/**
 * Only what the sidebar row draws or its captured menu actions use. Chat history/preview and the bodies of runs in its
 * helper family must not force a new node. A list item is kept only when all these primitive parts still match.
 * @param {{ title: string, latest_run_id: string, latest_status: string, latest_end_reason?: string | null, updated_at: number, pinned_at?: number | null, hidden_at?: number | null, unread?: boolean, unread_tasks?: string[], main_of?: string | null, loop_cron?: string | null, loop_next_at?: number | null, team?: { name: string } | null }} chat
 * @param {{ id: string, name: string }} agent
 * @param {number} children
 * @param {Array<{ title: string, detail: string }> | null} waits
 * @param {{ helpers: number, background: Array<{ title: string }> } | null} background
 */
export function chatRowKey(chat, agent, children, waits, background) {
  const lanes = chat.unread_tasks ?? [];
  const key = [
    chat.title,
    chat.latest_run_id,
    chat.latest_status,
    chat.latest_end_reason,
    chat.updated_at,
    chat.pinned_at === null,
    chat.hidden_at != null,
    chat.unread,
    chat.main_of,
    chat.loop_cron,
    chat.loop_next_at,
    chat.team?.name,
    agent.id,
    agent.name,
    children,
    background?.helpers,
    background?.background[0]?.title,
    lanes.length,
    ...lanes,
    waits?.length ?? -1,
  ];
  for (const wait of waits ?? []) {
    key.push(wait.title, wait.detail);
  }
  return key;
}

/** All row key parts are primitives, including the names and count of things it waits on. */
export function sameChatRow(before, after) {
  return before.length === after.length && after.every((part, index) => part === before[index]);
}
