// The writer of a bot's instructions (item 2150): one model call, on the bot instructions writer of Settings › Models,
// turns the bot's name, what the owner says it should do and the actions it may use into an instruction set the owner
// reads and edits before the bot is saved. The new-bot dialog and the agent editor share this field.

import { api } from "./api.js";
import { el } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { attempt } from "./ui.js";

/** The language the owner reads, named in English for a model ("Turkish"): the browser's own. */
export function ownerLanguage() {
  const code = (navigator.language || "en").split("-")[0];
  return new Intl.DisplayNames(["en"], { type: "language" }).of(code) ?? code;
}

/**
 * @typedef {{ name: string, role: string, brief: string, tools: string[] | null }} WriterSource
 * @typedef {{ instructions: string, model: string, prompt_version: number, problems: string[], calls: number, input_tokens: number, output_tokens: number }} WrittenInstructions
 */

/**
 * The instructions of a bot, written by the daemon's writer from `source`.
 * @param {WriterSource} source
 * @returns {Promise<WrittenInstructions>}
 */
export function writeInstructions(source) {
  return api.post("/agents/instructions", { ...source, language: ownerLanguage() });
}

/**
 * The button that writes `textarea`'s instructions from `source()` and the line under it that says what the check of
 * the draft still found. `write()` writes them (the button's press, and a form's save with the box empty); it resolves
 * once the box holds the draft, and rejects with the daemon's error, which the caller shows.
 * @param {{ textarea: HTMLTextAreaElement, source: () => WriterSource, ready: () => boolean }} options
 */
export function instructionsWriter({ textarea, source, ready }) {
  const label = el("span", null, t("botWriter.write"));
  const button = el("button", { class: "btn sm bot-writer-button", type: "button" }, icon("sparkles"), label);
  const note = el("p", { class: "hint bot-writer-note", hidden: true });
  let writing = false;

  function paint() {
    label.textContent = textarea.value.trim() === "" ? t("botWriter.write") : t("botWriter.writeAgain");
    button.disabled = writing || !ready();
  }

  async function write() {
    writing = true;
    button.classList.add("busy");
    note.hidden = false;
    note.textContent = t("botWriter.writing");
    paint();
    try {
      const written = await writeInstructions(source());
      textarea.value = written.instructions;
      // The draft is read from its top.
      textarea.setSelectionRange(0, 0);
      textarea.scrollTop = 0;
      textarea.dispatchEvent(new Event("input", { bubbles: true }));
      note.textContent = written.problems.length === 0 ? t("botWriter.readBeforeSaving") : t("botWriter.someStepsLackACheck");
    } catch (error) {
      note.hidden = true;
      throw error;
    } finally {
      writing = false;
      button.classList.remove("busy");
      paint();
    }
  }

  button.addEventListener("click", () => void attempt(write));
  textarea.addEventListener("input", paint);
  paint();
  return { button, note, write, paint, writing: () => writing };
}
