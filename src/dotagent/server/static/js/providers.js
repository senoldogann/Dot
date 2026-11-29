// The model providers and the typed judge's service: the daemon and the configuration call them by their ids, the
// page by the names people know.

import { el } from "./dom.js";
import { drawInked } from "./inked.js";
import { t } from "./i18n.js";

const LABELS = {
  openai: "OpenAI",
  anthropic: "Anthropic",
  opencode_go: t("providers.opencodeGo"),
  openrouter: "OpenRouter",
  google: "Google",
  antigravity: t("providers.googleAntigravity"),
  opencode: "OpenCode",
  claude_code: "Claude Code",
  ollama: "Ollama",
  typesafe: "TypeSafe",
};

// The providers with a mark of their own under static/icons/providers (item 108), OpenCode's free models wearing OpenCode
// Go's and the owner's Claude plan Anthropic's (item 1013); the rest wear the generic one.
const MARKED = new Set(["anthropic", "openai", "ollama", "opencode_go", "openrouter", "google", "antigravity", "opencode", "claude_code"]);

// The file each marked provider wears, OpenCode's free models OpenCode Go's, Claude Code Anthropic's, Antigravity's
// Gemini models the Gemini mark.
const FILES = { opencode: "opencode_go", claude_code: "anthropic", antigravity: "google" };

// The providers whose models answer only as an agent program of their own, to which a run goes whole (items 283 and
// 1013, `WHOLE_RUN_AGENTS` in llm/types.py): the program keeps its own window, and none can be a fallback model.
export const WHOLE_RUN = new Set(["opencode", "claude_code"]);

/** Whether a model of `provider` can do the work of `role` of Dot's own work (`answers_role` in llm/types.py): one that
 * answers only as its own agent cannot, but the owner's Claude plan may answer the review model's single questions,
 * and those of the improvement loop's roles, which play on it (items 1032 and 1033). */
export function answersRole(role, provider) {
  return !WHOLE_RUN.has(provider) || (role === "review" && provider === "claude_code");
}

/** Whether a run on a model of `provider` has Dot's tools (`runs_dots_tools` in llm/types.py): any but Zen's free
 * models, whose OpenCode agent gets a part of them; the Claude plan's run has every one (item 1063). */
export function runsDotsTools(provider) {
  return !WHOLE_RUN.has(provider) || provider === "claude_code";
}

/**
 * The mark of a provider: the provider's SVG (`static/icons/providers/`) drawn inline in the colour of the text around
 * it (item 959, `inked.js`); `data-provider` names the mark. An unknown provider wears the generic mark.
 * @param {string} provider
 */
export function providerMark(provider) {
  const named = MARKED.has(provider) ? provider : "generic";
  const mark = el("span", { class: "provider-mark", "data-provider": named, "aria-hidden": "true" });
  return drawInked(mark, `/icons/providers/${FILES[named] ?? named}.svg`);
}

// The name of a custom provider the owner added (item 1949, `CUSTOM_PROVIDER_NAME` in llm/types.py).
const CUSTOM_NAME = /^[a-z][a-z0-9_-]{0,31}$/;

/** The name of a provider as people know it, for headings and menus: a custom provider is called by the name the
 * owner gave it. */
export function providerLabel(provider) {
  const label = LABELS[provider];
  if (label !== undefined) {
    return label;
  }
  if (CUSTOM_NAME.test(provider)) {
    return provider;
  }
  throw new Error(`unknown provider: ${provider}`);
}

/** The provider of a model reference such as "openai:gpt-5.5" ("" when the reference names none). */
export function providerOf(ref) {
  const at = ref.indexOf(":");
  return at === -1 ? "" : ref.slice(0, at);
}

/** The kinds of task in the order the automatic check reads their models (`TASK_KINDS` in config.py). */
const TASK_KIND_ORDER = ["security", "quick", "deep", "writing", "code"];

/**
 * What the automatic other-family check (item 2114, `check_candidates` and `other_family_chain` in llm/roles.py) does
 * for runs on the main model: `family`, the main model's family (null when unknown: such runs get the usual check), and
 * `pick`, the first of the review model, the fallbacks and the task models whose family is known and differs from it
 * and whose provider answers review questions ("" for none). `models` is the status's `models`; `familyOf(ref)` the
 * family the model list gives a model, null when unknown.
 * @param {{ main: string, review: string, standby: string[], kinds?: Record<string, string> }} models
 * @param {(ref: string) => string | null} familyOf
 * @returns {{ family: string | null, pick: string }}
 */
export function otherFamilyPick(models, familyOf) {
  const family = familyOf(models.main);
  const kinds = models.kinds ?? {};
  const named = [models.review, ...models.standby, ...TASK_KIND_ORDER.map((kind) => kinds[kind] ?? "")];
  const pick = family === null ? undefined : named.find((ref) => ref !== "" && answersRole("review", providerOf(ref)) && familyOf(ref) !== null && familyOf(ref) !== family);
  return { family, pick: pick ?? "" };
}
