// Describe what you need (item 2684), at the head of the ready-made bots: the owner writes in a sentence what they want a
// bot for, and Dot's fast model picks the two or three bots of the gallery that fit, each over its own card with a line
// on why, so that its Use makes it as the card's always does. Under them, "Make a bot for just this" asks the few
// questions the model proposed (three at most) and opens the new-bot form with the sentence and the answers as what the
// bot should do: the form writes its instructions for the owner to read, and Create makes it, as any new bot.

import { api } from "./api.js";
import { ownerLanguage } from "./botwriter.js";
import { el } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { field } from "./panels.js";
import { attempt, formDialog } from "./ui.js";

// The longest sentence the daemon reads (`template_match.NEED_CHARS`).
const NEED_CHARS = 500;

/**
 * @typedef {{ id: string, why: string }} TemplatePick
 * @typedef {{ picks: TemplatePick[], name: string, questions: string[], model: string, prompt_version: number }} TemplateMatch
 */

/**
 * What the one-job bot should do, for the new-bot form: the owner's sentence, then each question they answered with its
 * answer on the line under it; a question left blank is left out.
 * @param {string} need
 * @param {string[]} questions
 * @param {string[]} answers in the order of `questions`
 * @returns {string}
 */
function oneJobBrief(need, questions, answers) {
  const answered = questions.flatMap((question, index) => {
    const answer = (answers[index] ?? "").trim();
    return answer === "" ? [] : [`${question}\n${answer}`];
  });
  return [need.trim(), ...answered].join("\n\n");
}

/**
 * The answers to the one-job bot's questions, or null when the dialog was closed. Continue with none answered is fine:
 * the sentence alone is then the brief.
 * @param {string} need
 * @param {string[]} questions
 * @returns {Promise<string[] | null>}
 */
async function oneJobAnswers(need, questions) {
  const inputs = questions.map((question) => el("input", { class: "input", type: "text", maxlength: "500", autocomplete: "off", "aria-label": question }));
  let answers = null;
  const { closed } = formDialog({
    title: t("needBox.makeTitle"),
    description: need,
    body: [...questions.map((question, index) => field(question, inputs[index], "")), el("p", { class: "hint need-secret-hint" }, icon("lock"), el("span", null, t("needBox.neverTypeSecrets")))],
    submitLabel: t("needBox.continue"),
    onSubmit: async () => {
      answers = inputs.map((input) => input.value);
      return true;
    },
  });
  return (await closed) ? answers : null;
}

/**
 * The box. `templates` holds every template of the gallery by id (Dot's own and the catalogue's); `cardOf(template)`
 * draws a template's card, whose Use makes its bot.
 * @template T
 * @param {{ templates: Map<string, T>, cardOf: (template: T) => HTMLElement }} options
 */
export function needBox({ templates, cardOf }) {
  const input = el("textarea", {
    class: "textarea need-input",
    rows: "2",
    maxlength: String(NEED_CHARS),
    placeholder: t("needBox.placeholder"),
    "aria-label": t("needBox.title"),
  });
  const label = el("span", null, t("needBox.find"));
  const find = el("button", { class: "btn sm need-find", type: "submit" }, icon("sparkles"), label);
  const status = el("p", { class: "hint need-status", role: "status", hidden: true });
  const results = el("div", { class: "need-results", hidden: true });
  const form = el("form", { class: "need-form" }, input, find);

  /** @param {string} need @param {TemplateMatch} match */
  function show(need, match) {
    const shown = match.picks.flatMap((pick) => {
      const template = templates.get(pick.id);
      return template === undefined ? [] : [{ pick, template }];
    });
    const make = el("button", { class: "btn need-make", type: "button" }, icon("plus"), el("span", null, t("needBox.makeOne")));
    make.addEventListener("click", () => void attempt(() => makeOne(need, match)));
    results.replaceChildren(
      shown.length === 0
        ? el("p", { class: "hint", dataset: { needNone: "" } }, t("needBox.noneFits"))
        : el(
            "div",
            { class: "need-picks" },
            shown.map(({ pick, template }) => el("div", { class: "need-pick", dataset: { template: pick.id } }, el("p", { class: "need-why" }, pick.why), cardOf(template))),
          ),
      make,
    );
    results.hidden = false;
  }

  /** @param {string} need @param {TemplateMatch} match */
  async function makeOne(need, match) {
    const answers = match.questions.length === 0 ? [] : await oneJobAnswers(need, match.questions);
    if (answers === null) {
      return;
    }
    const { openNewBot } = await import("./newbot.js");
    await openNewBot({ name: match.name, brief: oneJobBrief(need, match.questions, answers) });
  }

  async function ask() {
    const need = input.value.trim();
    if (need === "" || find.disabled) {
      return;
    }
    find.disabled = true;
    find.classList.add("busy");
    status.hidden = false;
    status.textContent = t("needBox.looking");
    try {
      /** @type {TemplateMatch} */
      const match = await api.post("/agent-templates/match", { need, language: ownerLanguage() });
      status.hidden = true;
      show(need, match);
    } catch (error) {
      status.hidden = true;
      throw error;
    } finally {
      find.disabled = false;
      find.classList.remove("busy");
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    void attempt(ask);
  });
  // Enter asks, as a search box does; Shift+Enter is a new line.
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      form.requestSubmit();
    }
  });
  return el("section", { class: "need-box", "aria-label": t("needBox.title") }, el("h3", { class: "template-group-head" }, t("needBox.title")), el("p", { class: "hint" }, t("needBox.hint")), form, status, results);
}
