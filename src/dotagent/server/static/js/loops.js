// The "/loop" command of a chat (item 281): "/loop 30m <message>" makes the message a loop of the chat, a schedule that
// asks it again (item 291). The loops themselves are listed in the side panel's Automations (automations.js), each with
// its "Stop repeating"; nothing of them stands over the composer (item 2782).

import { t } from "./i18n.js";

// "/loop", a rhythm (30m, 2h) and the message that the chat asks again on it (item 281); "/loop" alone or with a word
// that is not a rhythm is said how to write it (LOOP_HOW).
const LOOP_PATTERN = /^\/loop\s+(\d+\s*[mh])\s+([\s\S]+)$/i;
export const LOOP_WORD = /^\/loop(?:\s|$)/i;
export const LOOP_HOW = t("loops.writeLoopHowOftenAnd");

/** The rhythm (`every`, as the daemon reads it) and the message of `text` written as "/loop 30m <message>", or null. */
export function loopOf(text) {
  const found = LOOP_PATTERN.exec(text);
  return found === null ? null : { every: found[1].replace(/\s+/g, ""), message: found[2].trim() };
}
