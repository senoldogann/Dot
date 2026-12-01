// Deleting a bot and removing a group chat (items 462, 610 and 2326), each with the one confirmation it has wherever it
// is asked for: the bot's page, the team's page and the menus of the sidebar's rows. Each says whether it went.

import { api } from "./api.js";
import { t, tCount } from "./i18n.js";
import { confirmDialog, toast } from "./ui.js";

/**
 * Ask, then delete the bot. Its chats stay, as Dot's; its schedules are switched off with it (item 462), and the
 * dialog says how many: the ones on now.
 * @param {{ id: string, name: string }} record
 * @returns {Promise<boolean>}
 */
export async function deleteBot(record) {
  const schedules = (await api.get("/schedules")).filter((view) => view.record.options.agent_id === record.id && view.record.enabled);
  const switchedOff =
    schedules.length === 0 ? "" : t("views.agents.itsPartSwitchedOff", { part: tCount(schedules.length, "views.agents.countScheduleIs", "views.agents.countSchedulesAre") });
  const confirmed = await confirmDialog({
    title: t("views.agents.deleteName", { name: record.name }),
    message: t("views.agents.itsChatsStayAsDot", { switchedOff }),
    confirmLabel: t("views.agents.delete"),
    danger: true,
    focusCancel: true,
  });
  if (!confirmed) {
    return false;
  }
  await api.del(`/agents/${record.id}`);
  toast("ok", t("views.agents.nameDeleted", { name: record.name }));
  return true;
}

/**
 * Ask, then remove the team and nothing else: its bots stay the owner's, and its chats stay, as Dot's.
 * @param {{ id: string, name: string }} record
 * @returns {Promise<boolean>}
 */
export async function removeTeam(record) {
  const confirmed = await confirmDialog({
    title: t("views.teams.removeName", { name: record.name }),
    message: t("views.teams.onlyTheTeamGoesIts"),
    confirmLabel: t("views.teams.remove"),
    danger: true,
    focusCancel: true,
  });
  if (!confirmed) {
    return false;
  }
  await api.del(`/teams/${record.id}`);
  toast("ok", t("views.teams.nameRemovedItsAgentsAre", { name: record.name }));
  return true;
}
