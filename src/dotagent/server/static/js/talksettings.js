// The call screen's own settings (item 2767): the voice that speaks, how fast it speaks and the screen's background,
// kept in this browser as the other interface settings are (prefs.js: where storage is blocked a choice lasts for the
// page that made it). The same names, the same four speeds and the same seven backgrounds as Dot Next's
// `TalkSettings` (ios/Next/Data/TalkSettings.swift), the same words in both languages. Pure, so that it runs under
// Node without a page.
//
// The voice and the speed reach the daemon in one value of the Talk socket's address, `Kore:fast`
// (`dotagent.voice.talk_choice`): the voice's name, a colon, the speed's name.

import { readPref, writePref } from "./prefs.js";

/** Where the choices are kept in this browser. */
export const TALK_SETTINGS_KEY = "dot.talkSettings";

/**
 * Gemini Live's prebuilt voices the call screen offers: female first, each with the gender Google's voice list gives it.
 * @type {ReadonlyArray<{ id: string, kind: "female" | "male" }>}
 */
export const VOICES = [
  { id: "Kore", kind: "female" },
  { id: "Aoede", kind: "female" },
  { id: "Leda", kind: "female" },
  { id: "Zephyr", kind: "female" },
  { id: "Charon", kind: "male" },
  { id: "Fenrir", kind: "male" },
  { id: "Puck", kind: "male" },
  { id: "Orus", kind: "male" },
];

/** The speaking speeds, slowest first; the voice model is told to speak so (the session's instruction). */
export const PACES = ["slow", "normal", "fast", "veryfast"];

/**
 * The backgrounds, in the order the grid shows them. `living` ones move (softly, slowly); every one but the theme's
 * plain surface is dark, so the call screen takes the dark colours of the theme while it is on.
 * @type {ReadonlyArray<{ id: string, living: boolean, dark: boolean }>}
 */
export const BACKGROUNDS = [
  { id: "plain", living: false, dark: false },
  { id: "aurora", living: true, dark: true },
  { id: "polarNight", living: true, dark: true },
  { id: "midnightSun", living: true, dark: true },
  { id: "nebula", living: true, dark: true },
  { id: "sea", living: true, dark: true },
  { id: "dark", living: false, dark: true },
];

/** @typedef {{ voice: string, pace: string, background: string }} TalkSettings */

/** @type {TalkSettings} What a viewer who chose nothing has: the first voice, the normal speed, the theme's surface. */
export const DEFAULT_SETTINGS = { voice: "Kore", pace: "normal", background: "plain" };

const KNOWN = {
  voice: VOICES.map((voice) => voice.id),
  pace: PACES,
  background: BACKGROUNDS.map((background) => background.id),
};

/**
 * The settings `raw` holds, each field the default where it is missing or not a listed name: what a browser kept from
 * another version, or what a person edited by hand, never breaks the screen.
 * @param {unknown} raw
 * @returns {TalkSettings}
 */
export function cleanSettings(raw) {
  const given = raw !== null && typeof raw === "object" ? /** @type {Record<string, unknown>} */ (raw) : {};
  const pick = (field) => (KNOWN[field].includes(given[field]) ? /** @type {string} */ (given[field]) : DEFAULT_SETTINGS[field]);
  return { voice: pick("voice"), pace: pick("pace"), background: pick("background") };
}

/**
 * The settings kept in this browser; the defaults when none were kept or the stored text is not JSON.
 * @param {(key: string) => string | null} [read]
 * @returns {TalkSettings}
 */
export function loadSettings(read = readPref) {
  let stored = null;
  try {
    stored = JSON.parse(read(TALK_SETTINGS_KEY) ?? "null");
  } catch {
    // Not JSON, or storage that refuses to be read: the defaults.
  }
  return cleanSettings(stored);
}

/**
 * Keep `settings` in this browser, cleaned; returns what was kept.
 * @param {TalkSettings} settings
 * @param {(key: string, value: string) => void} [write]
 * @returns {TalkSettings}
 */
export function saveSettings(settings, write = writePref) {
  const clean = cleanSettings(settings);
  try {
    write(TALK_SETTINGS_KEY, JSON.stringify(clean));
  } catch {
    // Storage is blocked: the choice holds for this page, and the screen goes on.
  }
  return clean;
}

/**
 * `settings` with `field` changed to `value`, cleaned: a value that is not listed leaves it as it was.
 * @param {TalkSettings} settings
 * @param {"voice" | "pace" | "background"} field
 * @param {string} value
 * @returns {TalkSettings}
 */
export function withChoice(settings, field, value) {
  return cleanSettings({ ...settings, [field]: value });
}

/**
 * The value the Talk socket's address carries (`?voice=`): the voice's name and the speed's, `Kore:fast`.
 * @param {TalkSettings} settings
 */
export function socketVoice(settings) {
  const { voice, pace } = cleanSettings(settings);
  return `${voice}:${pace}`;
}

/**
 * Whether the background moves at all, in a page that asks for `reduced` motion or not: a still frame, never a motion,
 * where the viewer asked for none.
 * @param {string} background
 * @param {boolean} reduced
 */
export function backgroundMoves(background, reduced) {
  return !reduced && BACKGROUNDS.some((known) => known.id === background && known.living);
}

/**
 * Whether the call screen takes the theme's dark colours on `background`: every background but the plain surface is dark.
 * @param {string} background
 */
export function backgroundIsDark(background) {
  return BACKGROUNDS.some((known) => known.id === background && known.dark);
}

/**
 * The relative luminance of a colour (WCAG 2.x), its channels 0 to 255.
 * @param {[number, number, number]} rgb
 */
export function luminance([red, green, blue]) {
  const linear = [red, green, blue].map((channel) => {
    const scaled = channel / 255;
    return scaled <= 0.03928 ? scaled / 12.92 : ((scaled + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2];
}

/**
 * The contrast ratio of two colours (WCAG 2.x), 1 to 21: text wants 4.5, a ring or a line 3.
 * @param {[number, number, number]} one
 * @param {[number, number, number]} other
 */
export function contrast(one, other) {
  const [light, dark] = [luminance(one), luminance(other)].sort((a, b) => b - a);
  return (light + 0.05) / (dark + 0.05);
}

/**
 * `top` at `alpha` (0 to 1) over `under`: the colour that shows.
 * @param {[number, number, number]} top
 * @param {number} alpha
 * @param {[number, number, number]} under
 * @returns {[number, number, number]}
 */
export function composite(top, alpha, under) {
  return /** @type {[number, number, number]} */ ([0, 1, 2].map((index) => top[index] * alpha + under[index] * (1 - alpha)));
}
