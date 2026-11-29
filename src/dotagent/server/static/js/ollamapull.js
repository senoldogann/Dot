// The Pull of the Ollama on this Mac (item 2203): under its provider in a model list, the models Dot's configuration
// names that the Mac no longer has, each "not on this Mac" with a Pull, and "Pull a model…", which asks for a name (or
// one of a few suggested) in a dialog. The daemon asks the Mac's Ollama for it and the dialog shows its progress until
// it is pulled; then every list of models is read again (`MODELS_CHANGED`). A local install the owner asks for with a
// click; no run calls it.

import { api } from "./api.js";
import { el } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { pullName, pullPercent, pullSuggestions, pullWords, SUGGESTED_PULLS } from "./ollamarules.js";
import { forgetModels } from "./state.js";
import { formDialog, toast } from "./ui.js";

// What the window hears once a pull has added a model: each list of models reads them again.
export const MODELS_CHANGED = "dot:models-changed";
// How often the dialog reads the pull's progress.
const POLL_MS = 700;

/** Tell every list of models that the models changed: the list kept is forgotten and each reads them again. */
function modelsChanged() {
  forgetModels();
  window.dispatchEvent(new Event(MODELS_CHANGED));
}

/**
 * Have `listener` run each time a pull added a model, as long as `node` is on the page (or until the returned function
 * is called); the first time it runs after `node` has left the page it stops listening instead.
 * @param {Node} node
 * @param {() => void} listener
 * @returns {() => void}
 */
export function onModelsChanged(node, listener) {
  const heard = () => {
    if (!node.isConnected) {
      window.removeEventListener(MODELS_CHANGED, heard);
      return;
    }
    listener();
  };
  window.addEventListener(MODELS_CHANGED, heard);
  return () => window.removeEventListener(MODELS_CHANGED, heard);
}

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * The pull's dialog: the name (`name` filled in, or empty), the suggested names as buttons that fill it, and the
 * progress once Pull is pressed. Resolves to whether a model was pulled.
 * @param {{ name: string, missing: string[] }} options
 * @returns {Promise<boolean>}
 */
export function openPullDialog({ name, missing }) {
  const input = el("input", { class: "input mono", type: "text", value: name, autocomplete: "off", spellcheck: "false", "aria-label": t("ollamapull.modelName"), placeholder: SUGGESTED_PULLS[0] });
  const chips = el(
    "div",
    { class: "ollama-pull-suggestions", role: "group", "aria-label": t("ollamapull.suggested") },
    ...pullSuggestions(missing).map((one) =>
      el(
        "button",
        {
          class: "chip ollama-pull-suggestion",
          type: "button",
          onclick: () => {
            input.value = one;
            input.dispatchEvent(new Event("input", { bubbles: true }));
            input.focus();
          },
        },
        one,
      ),
    ),
  );
  const bar = el("progress", { class: "ollama-pull-bar", max: "100" });
  const words = el("span", { class: "ollama-pull-words", "aria-live": "polite" });
  const progress = el("div", { class: "ollama-pull-progress", hidden: true }, bar, words);

  function paint(pull) {
    progress.hidden = false;
    const percent = pullPercent(pull);
    if (percent === null) {
      bar.removeAttribute("value");
    } else {
      bar.value = percent;
    }
    words.textContent = pullWords(pull);
  }

  const dialog = formDialog({
    title: t("ollamapull.title"),
    description: t("ollamapull.description"),
    body: [
      el("label", { class: "field" }, el("span", { class: "field-label" }, t("ollamapull.modelName")), input, el("span", { class: "hint" }, t("ollamapull.nameHint"))),
      chips,
      progress,
    ],
    submitLabel: t("ollamapull.pull"),
    submitOnEnter: true,
    valid: () => pullName(input.value) !== "",
    size: "narrow",
    onSubmit: async () => {
      const model = pullName(input.value);
      let pull = await api.post("/models/ollama/pull", { model });
      paint(pull);
      while (!pull.done) {
        await wait(POLL_MS);
        const pulls = await api.get("/models/ollama/pulls");
        const found = pulls.find((one) => one.model === pull.model);
        // The daemon restarted since: the pull is no longer its own to tell.
        if (found === undefined) {
          progress.hidden = true;
          throw new Error(t("ollamapull.lost", { model: pull.model }));
        }
        pull = found;
        paint(pull);
      }
      if (pull.error !== null) {
        // The bar of a pull that broke would read as one still going: the failure is said alone.
        progress.hidden = true;
        throw new Error(t("ollamapull.failed", { model: pull.model, error: pull.error }));
      }
      toast("ok", t("ollamapull.pulled", { model: pull.model }));
      modelsChanged();
    },
  });
  return dialog.closed;
}

/**
 * What a model list shows under the Ollama on this Mac: each model of `missing` (the configuration names it, the Mac
 * lacks it) as "not on this Mac" with a Pull, then "Pull a model…".
 * @param {{ missing: string[] }} pull
 */
export function pullBlock({ missing }) {
  return el(
    "div",
    { class: "ollama-pull" },
    ...missing.map((model) =>
      el(
        "div",
        { class: "ollama-missing", dataset: { model } },
        el("span", { class: "ollama-missing-text" }, el("span", { class: "mono" }, model), el("span", { class: "ollama-missing-hint" }, t("ollamapull.notOnThisMac"))),
        el(
          "button",
          { class: "btn sm", type: "button", "aria-label": t("ollamapull.pullModel", { model }), onclick: () => void openPullDialog({ name: model, missing }) },
          icon("download"),
          t("ollamapull.pull"),
        ),
      ),
    ),
    el("button", { class: "btn sm ollama-pull-other", type: "button", onclick: () => void openPullDialog({ name: "", missing }) }, icon("download"), t("ollamapull.pullAModel")),
  );
}
