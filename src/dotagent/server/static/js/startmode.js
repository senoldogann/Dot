// The mode a chat's box starts at (item 2881). A chat starts on Auto, the message's words settling its mode (item 495):
// only a mode the owner picked in this chat's own box, which the daemon keeps for it (`choices`, item 199), is kept as
// picked. What a run ran in is no pick: its mode is what its words settled (research for "just look"), or a notice's
// Chat, so a chat that keeps no choices, and a Task kept before Auto, start on Auto. Pure, so that it runs under Node
// without a page.

/** The id of Auto (`AUTO_MODE` in choices.js), the mode of a message that names none. */
const AUTO = "auto";
/** The modes a chat's box keeps as the owner picked them: Task and a stored Share run are history, as before. */
const PICKED = new Set([AUTO, "chat", "research"]);

/**
 * The mode a chat's box starts at.
 * @param {{ mode: string } | null} kept the choices the daemon keeps for the chat, or null when it keeps none
 */
export function startingMode(kept) {
  return kept !== null && PICKED.has(kept.mode) ? kept.mode : AUTO;
}
