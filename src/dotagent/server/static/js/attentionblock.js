// The attention block (item 2776): what Dot needs from the owner, or waits on, said once per turn, in one component.
// It is a quiet tinted surface of the theme's own (css/app.css `.attention`, themes.css `--attention-*`), never a
// colour of its own, so it reads in every theme and scheme. The phone draws the same (`AttentionBlock.swift`).

import { el } from "./dom.js";
import { icon } from "./icons.js";
import { t } from "./i18n.js";
import { prose } from "./prose.js";

/**
 * One attention block: a small icon and a title, and under the title the words, when there are any.
 * @param {{ title: string, words?: string, iconName?: string }} spec `words` is the ask, drawn as prose; a block with
 *   only a title says what a status says (the run did not verify its work).
 */
export function attentionBlock({ title, words = "", iconName = "hand" }) {
  const text = words.trim();
  return el(
    "div",
    { class: "attention", role: "group", "aria-label": title },
    icon(iconName),
    el("div", { class: "attention-title" }, title),
    text === "" ? null : el("div", { class: "attention-words" }, prose(text)),
  );
}

/** What a run said, as it ended, it needs from the owner: the one block of the turn that says the ask. */
export function needsBlock(needs) {
  return attentionBlock({ title: t("outcome.needs"), words: needs });
}
