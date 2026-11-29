// The Ollama on this Mac in every model list (item 2203): its provider stays on the list whenever its server answered,
// though it has no model that can do the list's work, with words that say so and a Pull; the models Dot's
// configuration names that it no longer has are offered for a pull. What the pages draw of it is ollamapull.js.

import { t } from "./i18n.js";

export const OLLAMA = "ollama";
// What the pull's dialog offers besides the models the configuration names: one cloud model, served by ollama.com
// through this Mac's Ollama, and two small ones that run on the Mac, each able to call tools.
export const SUGGESTED_PULLS = ["gemma4:cloud", "qwen3:8b", "gpt-oss:20b"];

/**
 * @typedef {{ provider: string, models: Array<{ ref: string, tools: boolean }>, error?: string | null, pull?: boolean, missing?: string[] }} Listed
 * @typedef {{ provider: string, models: Array<{ ref: string, tools: boolean }>, why: string | null, pull?: { missing: string[] } }} Group
 * @typedef {{ model: string, status: string, completed: number, total: number, error: string | null, done: boolean }} Pull
 */

/**
 * `groups` (a list's own, by provider) with the Ollama on this Mac kept among them when its server answered: its group
 * carries `pull` (the models the configuration names that it lacks), and when it has no model for the list, its `why`
 * says so. It stands where the providers list it.
 * @param {Group[]} groups
 * @param {Listed[]} providers
 * @returns {Group[]}
 */
export function withOllama(groups, providers) {
  const listed = providers.find((one) => one.provider === OLLAMA);
  if (listed === undefined || listed.pull !== true) {
    return groups;
  }
  const pull = { missing: listed.missing ?? [] };
  // With chat models of its own, none of which the list can take, the list says that and not that it has none.
  const empty = listed.models.length === 0 ? t("ollamapull.noChatModel") : t("ollamapull.noModelForThis");
  const found = groups.find((group) => group.provider === OLLAMA);
  if (found !== undefined) {
    return groups.map((group) => (group === found ? { ...group, why: group.models.length === 0 ? (group.why ?? empty) : group.why, pull } : group));
  }
  const kept = { provider: OLLAMA, models: [], why: empty, pull };
  const order = providers.map((one) => one.provider);
  const at = groups.findIndex((group) => order.indexOf(group.provider) > order.indexOf(OLLAMA));
  return at === -1 ? [...groups, kept] : [...groups.slice(0, at), kept, ...groups.slice(at)];
}

/**
 * The models a list offers for the work it chooses a model for, by provider, the Ollama on this Mac kept: those `can`
 * takes; a provider with none is left out.
 * @param {Listed[]} providers
 * @param {(model: { ref: string, tools: boolean }) => boolean} can
 * @returns {Group[]}
 */
export function pickGroups(providers, can) {
  const groups = providers
    .map((one) => ({ provider: one.provider, models: one.models.filter(can), why: null }))
    .filter((group) => group.models.length > 0);
  return withOllama(groups, providers);
}

/**
 * The names the pull's dialog offers: the models the configuration names that the Mac lacks first, then the
 * suggested ones, each once.
 * @param {string[]} missing
 * @returns {string[]}
 */
export function pullSuggestions(missing) {
  return [...new Set([...missing, ...SUGGESTED_PULLS])];
}

/**
 * The name a pull asks for: what was typed, trimmed, without the provider's `ollama:`.
 * @param {string} typed
 */
export function pullName(typed) {
  const trimmed = typed.trim();
  return trimmed.startsWith(`${OLLAMA}:`) ? trimmed.slice(OLLAMA.length + 1) : trimmed;
}

/**
 * How far the part a pull downloads now has come, 0 to 100, or null while no size is known.
 * @param {Pull} pull
 * @returns {number | null}
 */
export function pullPercent(pull) {
  return pull.total > 0 ? Math.min(100, Math.floor((pull.completed / pull.total) * 100)) : null;
}

/**
 * A pull's progress in words: Ollama's step, and the share of the part it downloads.
 * @param {Pull} pull
 */
export function pullWords(pull) {
  const percent = pullPercent(pull);
  return percent === null ? pull.status : t("ollamapull.statusPercent", { status: pull.status, percent });
}
