// The look Dot wears before the owner chooses one, and the colours that stand for Dot (item 2983): Dot's icon is one colour
// everywhere, the colour of its own look (Settings › Dot's look), never a blue of the notification or of a theme's accent.
// Pure, so that Node reads it.

import { COLOUR_BY_ID } from "./character/skins.js";

/** Dot before the owner chooses: the round face in the amber of its old badge. */
export const DOT_LOOK = Object.freeze({ shape: "circle", expression: "neutral", colour: "amber" });

/** The colour of a look as a hex (the character's palette); Dot's own when the look names none the palette has. */
export function lookHex(look) {
  return (COLOUR_BY_ID.get(look.colour) ?? COLOUR_BY_ID.get(DOT_LOOK.colour)).hex;
}
