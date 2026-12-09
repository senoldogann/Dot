// A learned skill on its bot’s profile. The skill itself and its controls stay on the existing routes.

import { api } from "./api.js";
import { ago, el } from "./dom.js";
import { t, tCount } from "./i18n.js";
import { attempt, confirmDialog, toast } from "./ui.js";

/** Drop a learned skill after a confirmation; resolves to the list after it, or null when the owner kept it. */
async function dropSkill(skill) {
  const confirmed = await confirmDialog({
    title: t("views.skills.dropName", { name: skill.name }),
    message: t("views.skills.theSkillIsRemovedA"),
    confirmLabel: t("views.skills.drop"),
    danger: true,
    focusCancel: true,
  });
  if (!confirmed) {
    return null;
  }
  const page = await api.del(`/skills/learned/${encodeURIComponent(skill.name)}`);
  toast("ok", t("views.skills.droppedName", { name: skill.name }));
  return page.items;
}

/** Offer an agent's skill to every run, or to the agent's alone again; resolves to the list after it. */
async function shareSkill(skill, shared) {
  const page = await api.put(`/skills/learned/${encodeURIComponent(skill.name)}`, { shared });
  toast("ok", shared ? t("views.skills.nameIsOfferedToEvery", { name: skill.name }) : t("views.skills.nameIsAgentnameSAlone", { name: skill.name, agentName: skill.agentName }));
  return page.items;
}

/** Wake a learned skill that rests, for disuse, by hand or for a merge; resolves to the list after it. */
async function wakeSkill(skill) {
  const page = await api.post(`/skills/learned/${encodeURIComponent(skill.name)}/wake`, {});
  toast("ok", t("views.skills.nameIsAwakeTasksAre", { name: skill.name }));
  return page.items;
}

/**
 * One learned skill as a row: the name and the description, then the kind, the place, the agent whose it is, the runs
 * and the record. `skill.agentName` names the agent when the skill is one's; `onChanged` gets the list after an action.
 */
export function skillRow(skill, onChanged) {
  const drop = el("button", { class: "btn ghost sm", type: "button" }, t("views.skills.drop"));
  drop.addEventListener("click", () => attempt(async () => onChanged(await dropSkill(skill))));
  const share =
    skill.agent_id === null
      ? null
      : el("button", { class: "btn ghost sm", type: "button" }, skill.shared ? t("views.skills.keepToTheAgent") : t("views.skills.share"));
  if (share !== null) {
    share.addEventListener("click", () => attempt(async () => onChanged(await shareSkill(skill, !skill.shared))));
  }
  const record =
    skill.uses + skill.failures === 0
      ? t("views.skills.notReadByATask")
      : t("views.skills.partDoneAfterReadingIt", { part: tCount(skill.uses, "views.skills.countTask", "views.skills.countTasks"), failures: skill.failures });
  const whose =
    skill.agent_id === null
      ? null
      : el("span", { class: "chip" }, skill.shared ? t("views.skills.valueShared", { value: skill.agentName ?? t("views.skills.anAgent") }) : (skill.agentName ?? t("views.skills.anAgent")));
  // A skill that rests is not offered to runs (item 585): the row says so and Wake offers it again.
  const wake = skill.resting ? el("button", { class: "btn ghost sm", type: "button" }, t("views.skills.wake")) : null;
  if (wake !== null) {
    wake.addEventListener("click", () => attempt(async () => onChanged(await wakeSkill(skill))));
  }
  return el(
    "div",
    { class: "list-row" },
    el(
      "div",
      { class: "row-main" },
      el("div", { class: "row-title" }, skill.name),
      el("div", { class: "row-text" }, skill.description),
      el(
        "div",
        { class: "row-meta" },
        el("span", { class: "chip" }, skill.kind),
        whose,
        skill.resting ? el("span", { class: "chip" }, t("views.skills.resting")) : null,
        skill.pinned ? el("span", { class: "chip" }, t("views.skills.pinned")) : null,
        el("span", null, skill.host),
        el("span", null, t("views.skills.learnedFromPartLastAgo", { part: tCount(skill.runs.length, "views.skills.countTask", "views.skills.countTasks"), ago: ago(skill.updated_at) })),
        el("span", null, record),
      ),
    ),
    el("div", { class: "row-actions" }, wake, share, drop),
  );
}
