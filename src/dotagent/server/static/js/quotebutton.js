// Quoting a message (item 1972, item 2665): the Quote button in a message's foot, and in the sheet a hold opens, asks the
// open composer to show the message as a chip. The message sent still starts with it as a "> quote", which the model
// reads; the sent message shows that quote as its own bar, and the words after it as the bubble. The phone does the
// same with a swipe. `quoteOf`, `quoteChipText` and `quotedWords` are the phone's Quote.swift.

import { el } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";

/** The event the button sends on the document, with the message's words as its detail. */
export const QUOTE_EVENT = "dot-quote";

// The most characters of a message a quote keeps.
const QUOTE_CHARS = 280;

/**
 * `draft` with `words` quoted at its start: each line of the words (folded blank lines, cut at 280 characters with an
 * ellipsis) behind "> ", a blank line, then the draft without a quote it began with, which this one replaces.
 * The draft unchanged when there is nothing to quote.
 * @param {string} draft
 * @param {string} words
 */
export function quoteInto(draft, words) {
  const lines = words.split("\n").map((line) => line.trim());
  const kept = lines.filter((line, index) => !(line === "" && (index === 0 || lines[index - 1] === "")));
  const joined = kept.join("\n").trim();
  if (joined === "") {
    return draft;
  }
  const cut = joined.length > QUOTE_CHARS ? `${joined.slice(0, QUOTE_CHARS - 1)}…` : joined;
  const block = cut.split("\n").map((line) => (line === "" ? ">" : `> ${line}`)).join("\n");
  // Only a quote this module wrote is replaced; words that merely start with ">" stay.
  return `${block}\n\n${splitQuote(draft).words}`;
}

/**
 * The text of a message of files with no words: the files' line, under the quote the box held, if any.
 * @param {string} text what the box held
 * @param {string} filesLine the line that stands for the files
 */
export function quotedFilesMessage(text, filesLine) {
  return splitQuote(text).quote === null ? filesLine : `${text.trim()}\n\n${filesLine}`;
}

/**
 * `text` split into the quote it begins with (its lines without their "> ", `null` when there is none, and there is none
 * unless a blank line follows them) and the words after it. A command ("/btw", "/loop") and "is anything typed" are read from the words, not from the quote.
 * @param {string} text
 * @returns {{ quote: string | null, words: string }}
 */
/**
 * The quote a message is worth (the phone's `quoteOf`): its lines folded and cut at 280 characters, or null when there
 * is nothing to quote. What the chip shows and what a send puts in front of the field's words.
 * @param {string} words
 * @returns {string | null}
 */
export function quoteOf(words) {
  return splitQuote(quoteInto("", words)).quote;
}

/** The chip's line (the phone's `quoteChipText`): the quote's first line that says something, its spaces folded. */
export function quoteChipText(quote) {
  const line = quote.split("\n").find((row) => row.trim() !== "");
  return line === undefined ? "" : line.replace(/\s+/g, " ").trim();
}

/**
 * `words` with `quote` in front, as a send carries it (the phone's `quotedWords`): each line behind "> ", a blank line,
 * then the words. The words alone when there is no quote.
 * @param {string} words
 * @param {string | null} quote
 */
export function quotedWords(words, quote) {
  if (quote === null || quote === "") {
    return words;
  }
  const block = quote.split("\n").map((line) => (line === "" ? ">" : `> ${line}`)).join("\n");
  return `${block}\n\n${words}`;
}

/**
 * What a send reads from the box while the chip holds `quote` (item 2708): the words with the quote in front, as a message
 * carries it. `null` leaves the box as it stands: there is no quote, or the words are empty and no file is listed (a
 * quote alone is no message, and the chip stays a chip).
 * @param {string} words what the field holds
 * @param {string | null} quote the chip's quote
 * @param {number} files how many files are listed
 * @returns {string | null}
 */
export function quoteForSend(words, quote, files) {
  if (quote === null || quote === "" || (words.trim() === "" && files === 0)) {
    return null;
  }
  return quotedWords(words, quote);
}

export function splitQuote(text) {
  const lines = text.split("\n");
  const quoted = [];
  while (lines.length > 0 && lines[0].startsWith(">")) {
    quoted.push(lines.shift().replace(/^> ?/, ""));
  }
  // A quote is the block this module writes: its lines, then a blank one. Words that merely start with ">" (">3 files",
  // ">= 5") are words.
  if (quoted.length === 0 || lines.length === 0 || lines[0] !== "") {
    return { quote: null, words: text };
  }
  lines.shift();
  return { quote: quoted.join("\n"), words: lines.join("\n") };
}

/** The Quote button of a message whose words are `text` (a string, or a function that makes it when pressed). */
export function quoteButton(text) {
  return el(
    "button",
    {
      class: "btn ghost sm icon-only",
      type: "button",
      title: t("messages.quote"),
      "aria-label": t("messages.quote"),
      onclick: () => document.dispatchEvent(new CustomEvent(QUOTE_EVENT, { detail: typeof text === "function" ? text() : text })),
    },
    icon("cornerUpLeft"),
  );
}
