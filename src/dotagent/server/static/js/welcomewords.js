// Dot's welcome on an empty home (item 2184), as words and choices with no page: the greeting cut into the pieces it
// streams in, the pause after each, and the starters drawn from what is set up. The page is welcome.js.

import { t } from "./i18n.js";

/** Where the home keeps that it streamed the welcome for this empty Dot: shown once, then at once on every visit, until
 * a chat exists (the home forgets it then, so a Dot emptied again streams it again). */
export const WELCOME_KEY = "dot.welcomed";
export const STREAMED = "streamed";

// The pause after a word, after a comma and after a sentence's end, in ms: a reader's pace, quick enough that the whole
// greeting is in within two seconds or so.
const WORD_MS = 45;
const COMMA_MS = 140;
const SENTENCE_MS = 320;

/**
 * The greeting's pieces as they stream in: each word with the space after it, so that the pieces joined are the text.
 * @param {string} text
 * @returns {string[]}
 */
export function wordChunks(text) {
  return text.match(/\s*\S+\s*/g) ?? [];
}

/**
 * The pause after each piece of `chunks`, in ms: longer after a sentence's end or a dash, and after a comma.
 * @param {readonly string[]} chunks
 * @returns {number[]}
 */
export function chunkPauses(chunks) {
  return chunks.map((chunk) => {
    const word = chunk.trim();
    if (/[.!?…]$/.test(word) || word === "—") {
      return SENTENCE_MS;
    }
    return /[,;:]$/.test(word) ? COMMA_MS : WORD_MS;
  });
}

/**
 * The greeting in Dot's own voice: its name, the owner's when it is known, what it does and an invitation to begin.
 * @param {string} name what the owner calls Dot
 * @param {string} owner the owner's name, or ""
 */
export function welcomeText(name, owner) {
  const hello = owner === "" ? t("welcome.hello", { name }) : t("welcome.helloOwner", { name, owner });
  return `${hello} ${t("welcome.invite")}`;
}

/**
 * @typedef {{ id: string, icon: string, title: string, prompt: string, href: null }} PromptStarter
 * @typedef {{ id: string, icon: string, title: string, prompt: null, href: string }} SetupStarter
 * @typedef {PromptStarter | SetupStarter} Starter
 */

const MAX_STARTERS = 4;
// At most this many of the starters lead to a setup page, so that one always fills the composer.
const MAX_SETUP = 3;

/**
 * The starters under the composer, up to four, from what is set up: the inbox and the day when Google is ready for Dot;
 * otherwise the setup that matters after a fresh start (Google, the sign-ins, the phone), then what needs nothing set up.
 * `google` is null when the connections could not be read: neither Google's prompts nor its setup is offered then.
 * @param {{ steps: readonly { id: string, done: boolean }[] }} view `GET /assistant/first-steps`
 * @param {boolean | null} google whether Google is signed in in Dot's browser or lent by the owner's Chrome
 * @returns {Starter[]}
 */
export function startersOf(view, google) {
  const done = new Map(view.steps.map((step) => [step.id, step.done]));
  /** @type {Starter[]} */
  const setup = [];
  /** @type {Starter[]} */
  const prompts = [];
  if (google === true) {
    prompts.push(
      { id: "mail", icon: "mail", title: t("welcome.mailTitle"), prompt: t("welcome.mailPrompt"), href: null },
      { id: "calendar", icon: "calendar", title: t("welcome.calendarTitle"), prompt: t("welcome.calendarPrompt"), href: null },
    );
  } else if (google === false) {
    setup.push({ id: "google", icon: "plug", title: t("welcome.googleTitle"), prompt: null, href: "#/settings/connectors" });
  }
  if (done.get("passwords") === false) {
    setup.push({ id: "passwords", icon: "key", title: t("welcome.passwordsTitle"), prompt: null, href: "#/settings/vault" });
  }
  if (done.get("phone") === false) {
    setup.push({ id: "phone", icon: "smartphone", title: t("welcome.phoneTitle"), prompt: null, href: "#/settings/phone" });
  }
  prompts.push(
    { id: "downloads", icon: "download", title: t("welcome.downloadsTitle"), prompt: t("welcome.downloadsPrompt"), href: null },
    { id: "abilities", icon: "sparkles", title: t("welcome.abilitiesTitle"), prompt: t("welcome.abilitiesPrompt"), href: null },
  );
  const shownSetup = setup.slice(0, MAX_SETUP);
  return [...shownSetup, ...prompts].slice(0, MAX_STARTERS);
}

/**
 * Whether the home of `view` is empty: there is no chat yet.
 * @param {{ steps: readonly { id: string, done: boolean }[] }} view
 */
export function homeIsEmpty(view) {
  return !view.steps.some((step) => step.id === "chat" && step.done);
}
