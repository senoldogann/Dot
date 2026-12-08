// "Test with a sample" in the hook setup (item 2869, docs/hooks.md): a sample call built from the fields typed so far,
// and what a run would be given of each: kept as it is, or kept with a secret masked. The daemon answers
// (`POST /hooks/preview`) and starts nothing; this draws the answer under the form's fields.

import { api } from "./api.js";
import { el } from "./dom.js";
import { explain } from "./errors.js";
import { t } from "./i18n.js";

/** The word for a field's state. @param {string} state */
function stateWords(state) {
  if (state === "masked") {
    return t("views.hooks.previewMasked");
  }
  return state === "missing" ? t("views.hooks.previewMissing") : t("views.hooks.previewKept");
}

/**
 * The answer as a block of the form: a line that says how many secrets were masked, a row a field, the words the run
 * would read first (folded), and that nothing was started.
 * @param {{ fields: Array<{ path: string, state: string, sent: string, shown: string }>, masks: number, words: string }} answer
 */
function previewBlock(answer) {
  const summary =
    answer.fields.length === 0
      ? t("views.hooks.previewNoFields")
      : answer.masks === 0
        ? t("views.hooks.previewNoMask")
        : t("views.hooks.previewMasks", { count: answer.masks });
  return el(
    "div",
    { class: "hook-preview" },
    el("p", { class: "hook-preview-summary" }, summary),
    el(
      "ul",
      { class: "hook-preview-fields", "aria-label": t("views.hooks.previewFields") },
      answer.fields.map((field) =>
        el(
          "li",
          { class: `hook-preview-field ${field.state}` },
          el("code", { class: "hook-value" }, field.path),
          el("span", { class: "hook-preview-state" }, stateWords(field.state)),
          el("span", { class: "hook-preview-values hint" }, t("views.hooks.previewSent", { sent: field.sent === "" ? "—" : field.sent }), " → ", t("views.hooks.previewShown", { shown: field.shown })),
        ),
      ),
    ),
    el("details", { class: "hook-preview-words" }, el("summary", {}, t("views.hooks.previewWords")), el("pre", { class: "hook-value" }, answer.words)),
    el("p", { class: "hint" }, t("views.hooks.previewNothingStarted")),
  );
}

/**
 * The button and the place its answer is drawn. `draft` reads the form: `{ name, binding, template, fields }`.
 * @param {() => { name: string, binding: string, template: string, fields: string[] }} draft
 */
export function samplePreview(draft) {
  const result = el("div", { class: "hook-preview-result", role: "status", "aria-live": "polite" });
  const button = el(
    "button",
    {
      class: "btn sm",
      type: "button",
      onclick: async () => {
        button.disabled = true;
        try {
          result.replaceChildren(previewBlock(await api.post("/hooks/preview", draft())));
          result.scrollIntoView({ block: "nearest" });
        } catch (error) {
          result.replaceChildren(el("p", { class: "note bad" }, explain(error).text));
        } finally {
          button.disabled = false;
        }
      },
    },
    t("views.hooks.testWithSample"),
  );
  return { button, result };
}
