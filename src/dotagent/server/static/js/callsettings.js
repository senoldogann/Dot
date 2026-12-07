// What the call screen draws of its own settings (item 2767; the choices and their rules are talksettings.js): a
// background's layers, and the "Voice settings" sheet the gear at the screen's top right opens, with three groups of
// choices: the voice (each labelled female or male), the speaking speed, and the background (a grid of small previews
// that move as the background will, only slower to see). The phone has the same sheet (`CallSettingsSheet`).

import { el } from "./dom.js";
import { t } from "./i18n.js";
import { BACKGROUNDS, PACES, VOICES } from "./talksettings.js";

// The four layers a living background is painted with (css/app.css, `.call-backdrop`); the plain surface and the dark one
// have none.
const LAYERS = ["bd-a", "bd-b", "bd-c", "bd-d"];

const PACE_WORDS = {
  slow: "talk.pace.slow",
  normal: "talk.pace.normal",
  fast: "talk.pace.fast",
  veryfast: "talk.pace.veryfast",
};
const BACKGROUND_WORDS = {
  plain: "talk.background.plain",
  aurora: "talk.background.aurora",
  polarNight: "talk.background.polarNight",
  midnightSun: "talk.background.midnightSun",
  nebula: "talk.background.nebula",
  sea: "talk.background.sea",
  dark: "talk.background.dark",
};
const STEPS = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 };

/** A background `id`'s layers, for the screen and for its preview. */
export function backdropFor(id) {
  const living = BACKGROUNDS.some((known) => known.id === id && known.living);
  return el("div", { class: "call-backdrop", "aria-hidden": "true", dataset: { backdrop: id } }, living ? LAYERS.map((layer) => el("span", { class: layer })) : null);
}

/**
 * A group of radio buttons labelled `title`: one is on (`current`), the arrow keys move it, and a press or a move calls
 * `pick(id)`. `items` are `{ id, button }`, the buttons made by the caller.
 */
function radios(field, title, items, current, pick) {
  const titleId = `call-group-${field}`;
  const refresh = (value) => {
    for (const { id, button } of items) {
      button.setAttribute("aria-checked", String(id === value));
      button.tabIndex = id === value ? 0 : -1;
    }
  };
  for (const { id, button } of items) {
    button.setAttribute("role", "radio");
    button.addEventListener("click", () => {
      refresh(id);
      pick(id);
    });
  }
  refresh(current);
  const box = el("div", { class: "call-group", role: "radiogroup", "aria-labelledby": titleId }, el("p", { class: "call-group-title", id: titleId }, title));
  const grid = el("div", { class: field === "background" ? "call-choices call-backdrops" : "call-choices" }, items.map((item) => item.button));
  grid.addEventListener("keydown", (event) => {
    const step = STEPS[event.key];
    if (step === undefined) {
      return;
    }
    event.preventDefault();
    const at = items.findIndex((item) => item.button === document.activeElement);
    const next = items[(Math.max(at, 0) + step + items.length) % items.length];
    next.button.focus();
    next.button.click();
  });
  box.append(grid);
  return box;
}

function voiceButton({ id, kind }) {
  const kindWords = t(kind === "female" ? "talk.female" : "talk.male");
  return {
    id,
    button: el("button", { class: "call-choice call-voice", type: "button", "aria-label": `${id}, ${kindWords}`, dataset: { voice: id } }, id, el("small", null, kindWords)),
  };
}

function paceButton(id) {
  return { id, button: el("button", { class: "call-choice call-pace", type: "button", dataset: { pace: id } }, t(PACE_WORDS[id])) };
}

function swatchButton(id) {
  return {
    id,
    button: el(
      "button",
      { class: "call-swatch", type: "button", dataset: { backdrop: id } },
      backdropFor(id),
      el("span", { class: "call-swatch-label" }, t(BACKGROUND_WORDS[id])),
    ),
  };
}

/**
 * The sheet and the scrim behind it, to put in the call screen: `current` is `{ voice, pace, background }`, `pick(field,
 * id)` is told of each choice and `done()` of the sheet's own button.
 * @returns {{ scrim: HTMLElement, sheet: HTMLElement }}
 */
export function createSettingsSheet(current, pick, done) {
  const heading = el("h3", { class: "call-sheet-title", id: "call-sheet-title" }, t("talk.settings"));
  const finish = el("button", { class: "call-sheet-done", type: "button" }, t("talk.settingsDone"));
  finish.addEventListener("click", done);
  const sheet = el(
    "div",
    { class: "call-sheet", role: "dialog", "aria-modal": "true", "aria-labelledby": "call-sheet-title" },
    el("div", { class: "call-sheet-head" }, heading, finish),
    radios("voice", t("talk.voice"), VOICES.map(voiceButton), current.voice, (id) => pick("voice", id)),
    radios("pace", t("talk.pace"), PACES.map(paceButton), current.pace, (id) => pick("pace", id)),
    radios("background", t("talk.background"), BACKGROUNDS.map((known) => swatchButton(known.id)), current.background, (id) => pick("background", id)),
  );
  const scrim = el("div", { class: "call-sheet-scrim", "aria-hidden": "true" });
  scrim.addEventListener("click", done);
  return { scrim, sheet };
}
