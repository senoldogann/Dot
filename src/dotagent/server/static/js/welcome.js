// Dot's welcome on an empty home (item 2184): while there is no chat, the greeting under Dot's face is a short message
// in Dot's own voice that streams in word by word, written by the page (no model is called), and under the composer up
// to four starters drawn from what is set up, each a tap that fills the composer or opens the page that sets it up. It
// streams once for an empty Dot (`WELCOME_KEY`, kept once it streamed to its end) and stands at once on every later
// visit, and at once under `prefers-reduced-motion`. Nothing runs once it is in: the last timer ends with the last word.

import { el } from "./dom.js";
import { icon } from "./icons.js";
import { readPref, writePref } from "./prefs.js";
import { chunkPauses, STREAMED, WELCOME_KEY, wordChunks } from "./welcomewords.js";
import { t } from "./i18n.js";

/**
 * The greeting, streamed into `target` once for this empty Dot, else written at once. Returns `stop()`, which writes
 * what is left at once and clears the timer.
 * @param {HTMLElement} target
 * @param {string} text
 * @param {() => void} done called once the whole text stands
 */
function streamInto(target, text, done) {
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches || readPref(WELCOME_KEY) === STREAMED;
  const chunks = wordChunks(text);
  if (still) {
    target.textContent = text;
    done();
    return () => undefined;
  }
  const pauses = chunkPauses(chunks);
  let next = 0;
  let timer = 0;
  const step = () => {
    target.append(el("span", { class: "welcome-word" }, chunks[next]));
    next += 1;
    if (next === chunks.length) {
      timer = 0;
      // Streamed to its end: a visit left halfway streams it whole the next time.
      writePref(WELCOME_KEY, STREAMED);
      done();
      return;
    }
    timer = window.setTimeout(step, pauses[next - 1]);
  };
  timer = window.setTimeout(step, 0);
  return () => {
    if (timer === 0) {
      return;
    }
    clearTimeout(timer);
    timer = 0;
    target.append(chunks.slice(next).join(""));
    done();
  };
}

/** @param {import("./welcomewords.js").Starter} starter @param {(prompt: string) => void} fill */
function starterNode(starter, fill) {
  const words = [icon(starter.icon), el("span", { class: "home-starter-title" }, starter.title)];
  if (starter.prompt === null) {
    return el("a", { class: "home-starter", href: starter.href, dataset: { starter: starter.id } }, ...words, icon("chevron"));
  }
  const prompt = starter.prompt;
  return el("button", { class: "home-starter", type: "button", dataset: { starter: starter.id }, onclick: () => fill(prompt) }, ...words);
}

/**
 * The welcome: `greeting` (the message, for the place of the presence's greeting), `starters` (the row under the
 * composer, empty until `offer` is given them and the message is in), `offer(starters)`, and `dispose()`.
 * @param {string} text the message (welcomewords.js `welcomeText`)
 * @param {(prompt: string) => void} fill puts a starter's words in the composer
 */
export function buildWelcome(text, fill) {
  const shown = el("span", { "aria-hidden": "true" });
  const greeting = el("p", { class: "home-greeting home-welcome" }, el("span", { class: "visually-hidden" }, text), shown);
  const starters = el("div", { class: "home-starters", role: "group", "aria-label": t("welcome.starters"), hidden: true });
  /** @type {import("./welcomewords.js").Starter[] | null} */
  let offered = null;
  let said = false;
  const paint = () => {
    if (offered === null || !said) {
      return;
    }
    starters.replaceChildren(...offered.map((starter) => starterNode(starter, fill)));
    starters.hidden = offered.length === 0;
  };
  const stop = streamInto(shown, text, () => {
    said = true;
    paint();
  });
  return {
    greeting,
    starters,
    /** @param {import("./welcomewords.js").Starter[]} list */
    offer: (list) => {
      offered = list;
      paint();
    },
    dispose: stop,
  };
}
