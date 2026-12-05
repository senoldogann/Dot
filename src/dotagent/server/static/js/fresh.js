// Start fresh (item 2609): each bot, Dot included, has one main chat, which it opens on and the owner's messages to it go
// on in (item 2608); Start fresh leaves it for an empty chat, whose first message starts the bot's new main chat. Nothing
// is deleted: the chat it leaves stays in the list, the search and its link, with everything it holds.

import { api } from "./api.js";

/**
 * Start fresh with the bot `agentId` (`"dot"` for Dot): the daemon's pointer to its main chat names no chat. The
 * request is one of `/agents`, so the pages that show the bots read them again (`AGENTS_CHANGED_EVENT`).
 * @param {string} agentId
 * @returns {Promise<{ agent_id: string, left: string | null }>}
 */
export async function startFreshWith(agentId) {
  return api.post(`/agents/${encodeURIComponent(agentId)}/fresh`, null);
}

/**
 * Start fresh with the team `teamId` (item 2650): a team has one main chat as a bot has, and its pointer names none now.
 * @param {string} teamId
 * @returns {Promise<{ team_id: string, left: string | null }>}
 */
export async function startFreshWithTeam(teamId) {
  return api.post(`/teams/${encodeURIComponent(teamId)}/fresh`, null);
}
