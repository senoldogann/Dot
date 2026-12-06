// What the rows of the sidebar's bots and group chats say (item 2256), from what the page reads: pure, so the node tests
// read it (sidebots.js draws the rows).

import { t } from "./i18n.js";

// Dot's id among the agents (actors.js `DOT_ID`, which the page's faces read; that module needs the page).
const DOT_ID = "dot";
// The run states of a chat whose latest run works (`queued` is about to), as the list's own rows read them.
export const WORKING = new Set(["queued", "running", "ending"]);
// How many of a group chat's bots its row shows the faces of: two, in the square a bot's face takes.
const TEAM_FACES = 2;
// Where the ready-made bots are (item 2327): the Bots page with its gallery of single bots open and in sight
// (views/agents.js reads `ready`). The sidebar's bots menu and the new bot's dialog lead there.
export const READY_BOTS_HREF = "#/settings/agents?ready=bots";

/**
 * @typedef {{ id: string, name: string, look: object | null, state: "needs" | "working" | "rest", line: string,
 *   at: number | null, unread: boolean, home: { latest_run_id: string } | null, hidden: boolean }} BotEntry
 * @typedef {{ id: string, name: string, members: Array<{ id: string, look: object | null }>,
 *   state: "needs" | "working" | "rest", line: string, at: number | null, unread: boolean }} TeamEntry
 */

/** Whether a team leads the chat: it is the group chat's then, not Dot's (item 2256). */
function ledByTeam(chat) {
  return chat.team !== null && chat.team !== undefined && chat.team.id === chat.actor_id;
}

/**
 * A bot's chats among `chats` (pure), the one that moved last first: those of its latest run (`actor_id`, none for
 * Dot's) that no team leads. Its row and its menu's Mark read (item 2326) read the same ones.
 * @template {{ actor_id?: string | null, team?: { id: string } | null, updated_at: number }} Chat
 * @param {string} id
 * @param {Chat[]} chats
 * @returns {Chat[]}
 */
export function botChats(id, chats) {
  return chats.filter((chat) => (chat.actor_id ?? DOT_ID) === id && !ledByTeam(chat)).sort((one, other) => other.updated_at - one.updated_at);
}

/**
 * The chats of the bot or the team `open` is with, `open` among them (pure, item 2722): a chat a team leads goes with
 * the team's, any other with its bot's (Dot's for none), the one that moved last first.
 * @template {{ actor_id?: string | null, team?: { id: string } | null, updated_at: number }} Chat
 * @param {Chat} open
 * @param {Chat[]} chats
 * @returns {Chat[]}
 */
export function chatsAlike(open, chats) {
  return ledByTeam(open) ? teamChats(/** @type {string} */ (open.actor_id), chats) : botChats(open.actor_id ?? DOT_ID, chats);
}

/**
 * The chats a team leads among `chats` (pure), the one that moved last first.
 * @template {{ actor_id?: string | null, team?: { id: string } | null, updated_at: number }} Chat
 * @param {string} id
 * @param {Chat[]} chats
 * @returns {Chat[]}
 */
export function teamChats(id, chats) {
  return chats.filter((chat) => ledByTeam(chat) && chat.actor_id === id).sort((one, other) => other.updated_at - one.updated_at);
}

/**
 * Whether the lifecycle stream going live calls for a read of the agents (pure, item 2708). The stream replays nothing, so
 * the agents are read at every live but the first, when the read as Dot opened stands (item 2679). That read stands only
 * if it gave the agents: one that failed draws none, and the first live reads them again.
 * @param {{ first: boolean, opened: boolean }} live `first`: the first time the stream is live; `opened`: the newest read
 *   of the agents gave them
 */
export function agentsReadOnLive({ first, opened }) {
  return !first || !opened;
}

/**
 * The bots' rows (pure): one per agent of `agents` (the `GET /agents` summaries, Dot first, in their order), from the
 * chats the list holds (`chats`, a row each, `actor_id` the agent of its latest run, none for Dot's) and the chats that
 * wait for the owner (`waiting`, their ids). A chat a team leads is the group chat's, not its lead's.
 * @param {Array<{ record: { id: string, name: string, role: string, look?: object | null, hidden_at?: number | null }, home?: { latest_run_id: string } | null }>} agents
 * @param {Array<{ id: string, actor_id?: string | null, team?: { id: string } | null, latest_status: string,
 *   unread?: boolean, updated_at: number, last_message?: string, title: string }>} chats
 * @param {Set<string>} waiting
 * @param {string} dotName what the owner calls Dot
 * @returns {BotEntry[]}
 */
export function botEntries(agents, chats, waiting, dotName) {
  return agents.map(({ record, home }) => {
    const own = botChats(record.id, chats);
    const needs = own.some((chat) => waiting.has(chat.id) || chat.latest_status === "blocked");
    const working = own.some((chat) => WORKING.has(chat.latest_status));
    const newest = own[0];
    const said = (newest?.last_message ?? "").trim() || (newest?.title ?? "").trim() || record.role;
    return {
      id: record.id,
      name: record.id === DOT_ID ? dotName : record.name,
      look: record.look ?? null,
      state: needs ? "needs" : working ? "working" : "rest",
      line: needs ? t("side.needsYou") : working ? t("side.workingNow") : said,
      at: newest?.updated_at ?? null,
      unread: own.some((chat) => chat.unread === true),
      home: home ?? null,
      // The owner hid it (item 2465): its row stands under Hidden while none of its chats waits for them. Dot never is.
      hidden: record.id !== DOT_ID && record.hidden_at !== null && record.hidden_at !== undefined,
    };
  });
}

/**
 * The group chats' rows (pure), from `GET /teams`: each team's name, the faces of its first bots, and where it stands
 * as a bot's row says it (item 2277): Needs you or Working… while one of the chats it leads does (`chats`, the list's
 * rows; `waiting`, the ids of those that wait for the owner), else its newest chat's last words, else what it is for or
 * who is in it; with the age of its newest chat and whether one of its chats is unread. A team's row said nothing of
 * its chats: a group chat at work showed nowhere at the head of the sidebar (the owner's report of 2026-11-30).
 * @param {Array<{ record: { id: string, name: string, purpose?: string }, members?: Array<{ id: string, name: string,
 *   look?: object | null }>, latest?: { updated_at: number } | null }>} teams
 * @param {Array<{ id: string, actor_id?: string | null, team?: { id: string } | null, latest_status: string,
 *   unread?: boolean, updated_at: number, last_message?: string }>} chats
 * @param {Set<string>} waiting
 * @returns {TeamEntry[]}
 */
export function teamEntries(teams, chats, waiting) {
  return teams.map(({ record, members, latest }) => {
    const bots = members ?? [];
    const purpose = (record.purpose ?? "").trim();
    const own = teamChats(record.id, chats);
    const needs = own.some((chat) => waiting.has(chat.id) || chat.latest_status === "blocked");
    const working = own.some((chat) => WORKING.has(chat.latest_status));
    const said = (own[0]?.last_message ?? "").trim() || (purpose !== "" ? purpose : bots.map((bot) => bot.name).join(", "));
    return {
      id: record.id,
      name: record.name,
      members: bots.slice(0, TEAM_FACES).map((bot) => ({ id: bot.id, look: bot.look ?? null })),
      state: needs ? "needs" : working ? "working" : "rest",
      line: needs ? t("side.needsYou") : working ? t("side.workingNow") : said,
      // The list holds only the newest chats: a team whose chats are all older keeps the age `GET /teams` read.
      at: own[0]?.updated_at ?? latest?.updated_at ?? null,
      unread: own.some((chat) => chat.unread === true),
    };
  });
}
