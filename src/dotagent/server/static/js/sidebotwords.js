// What the rows of the sidebar's bots and group chats say (item 2256), from what the page reads: pure, so the node tests
// read it (sidebots.js draws the rows).

import { t } from "./i18n.js";

// Dot's id among the agents (actors.js `DOT_ID`, which the page's faces read; that module needs the page).
const DOT_ID = "dot";
// The run states of a chat whose latest run works (`queued` is about to), as the list's own rows read them.
const WORKING = new Set(["queued", "running", "ending"]);
// How many of a group chat's bots its row shows the faces of: two, in the square a bot's face takes.
const TEAM_FACES = 2;

/**
 * @typedef {{ id: string, name: string, look: object | null, state: "needs" | "working" | "rest", line: string,
 *   at: number | null, unread: boolean, home: { latest_run_id: string } | null }} BotEntry
 * @typedef {{ id: string, name: string, members: Array<{ id: string, look: object | null }>, line: string,
 *   at: number | null }} TeamEntry
 */

/**
 * The bots' rows (pure): one per agent of `agents` (the `GET /agents` summaries, Dot first, in their order), from the
 * chats the list holds (`chats`, a row each, `actor_id` the agent of its latest run, none for Dot's) and the chats that
 * wait for the owner (`waiting`, their ids). A chat a team leads is the group chat's, not its lead's.
 * @param {Array<{ record: { id: string, name: string, role: string, look?: object | null }, home?: { latest_run_id: string } | null }>} agents
 * @param {Array<{ id: string, actor_id?: string | null, team?: { id: string } | null, latest_status: string,
 *   unread?: boolean, updated_at: number, last_message?: string, title: string }>} chats
 * @param {Set<string>} waiting
 * @param {string} dotName what the owner calls Dot
 * @returns {BotEntry[]}
 */
export function botEntries(agents, chats, waiting, dotName) {
  return agents.map(({ record, home }) => {
    const own = chats
      .filter((chat) => (chat.actor_id ?? DOT_ID) === record.id && !(chat.team !== null && chat.team !== undefined && chat.team.id === chat.actor_id))
      .sort((one, other) => other.updated_at - one.updated_at);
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
    };
  });
}

/**
 * The group chats' rows (pure), from `GET /teams`: each team's name, the faces of its first bots and what it is for or
 * who is in it, with the age of its newest chat.
 * @param {Array<{ record: { id: string, name: string, purpose?: string }, members?: Array<{ id: string, name: string,
 *   look?: object | null }>, latest?: { updated_at: number } | null }>} teams
 * @returns {TeamEntry[]}
 */
export function teamEntries(teams) {
  return teams.map(({ record, members, latest }) => {
    const bots = members ?? [];
    const purpose = (record.purpose ?? "").trim();
    return {
      id: record.id,
      name: record.name,
      members: bots.slice(0, TEAM_FACES).map((bot) => ({ id: bot.id, look: bot.look ?? null })),
      line: purpose !== "" ? purpose : bots.map((bot) => bot.name).join(", "),
      at: latest?.updated_at ?? null,
    };
  });
}

