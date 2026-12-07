// The call screen's own settings (talksettings.js, item 2767): the stored choices, what reaches the daemon, and the
// colours of the backgrounds held to their contrast. The names are held equal to the daemon's (`talk_choice.py`) and to
// Dot Next's (`TalkSettings.swift`), the words to both catalogues.

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

import { EN } from "../../src/dotagent/server/static/js/lang/en.js";
import { TR } from "../../src/dotagent/server/static/js/lang/tr.js";
import {
  BACKGROUNDS,
  DEFAULT_SETTINGS,
  PACES,
  TALK_SETTINGS_KEY,
  VOICES,
  backgroundIsDark,
  backgroundMoves,
  cleanSettings,
  composite,
  contrast,
  loadSettings,
  saveSettings,
  socketVoice,
  withChoice,
} from "../../src/dotagent/server/static/js/talksettings.js";

const ROOT = new URL("../../", import.meta.url);
const read = (path) => readFileSync(new URL(path, ROOT), "utf8");

/** A browser's storage as `readPref` and `writePref` see it: a map, or one that throws. */
function memory(initial = {}) {
  const held = new Map(Object.entries(initial));
  return { held, read: (key) => held.get(key) ?? null, write: (key, value) => held.set(key, value) };
}

test("a viewer who chose nothing has the first voice, the normal speed and the theme's surface", () => {
  assert.deepEqual(loadSettings(memory().read), { voice: "Kore", pace: "normal", background: "plain" });
  assert.deepEqual(DEFAULT_SETTINGS, { voice: "Kore", pace: "normal", background: "plain" });
});

test("a choice is kept and comes back after a reload", () => {
  const storage = memory();
  saveSettings({ voice: "Puck", pace: "veryfast", background: "aurora" }, storage.write);
  assert.ok(storage.held.has(TALK_SETTINGS_KEY));
  assert.deepEqual(loadSettings(storage.read), { voice: "Puck", pace: "veryfast", background: "aurora" });
});

test("stored text that is not settings, or names that are not listed, give the defaults field by field", () => {
  assert.deepEqual(loadSettings(memory({ [TALK_SETTINGS_KEY]: "{not json" }).read), DEFAULT_SETTINGS);
  assert.deepEqual(loadSettings(memory({ [TALK_SETTINGS_KEY]: "null" }).read), DEFAULT_SETTINGS);
  assert.deepEqual(loadSettings(memory({ [TALK_SETTINGS_KEY]: "[1,2]" }).read), DEFAULT_SETTINGS);
  const mixed = JSON.stringify({ voice: "Nobody", pace: "fast", background: "sea" });
  assert.deepEqual(loadSettings(memory({ [TALK_SETTINGS_KEY]: mixed }).read), { voice: "Kore", pace: "fast", background: "sea" });
  assert.deepEqual(cleanSettings({ voice: 7, pace: null, background: {} }), DEFAULT_SETTINGS);
});

test("a storage that is blocked leaves the defaults and does not stop a choice", () => {
  const blocked = () => {
    throw new Error("blocked");
  };
  assert.deepEqual(loadSettings(blocked), DEFAULT_SETTINGS);
  assert.deepEqual(saveSettings({ voice: "Leda", pace: "fast", background: "sea" }, blocked), { voice: "Leda", pace: "fast", background: "sea" });
  // Node has no localStorage either, which is the blocked case of `readPref` and `writePref`: the defaults, and a
  // choice that lasts for the page.
  assert.deepEqual(loadSettings(), DEFAULT_SETTINGS);
  assert.deepEqual(saveSettings({ voice: "Orus", pace: "slow", background: "nebula" }), { voice: "Orus", pace: "slow", background: "nebula" });
  assert.deepEqual(loadSettings(), { voice: "Orus", pace: "slow", background: "nebula" });
});

test("a change takes only a listed name", () => {
  assert.equal(withChoice(DEFAULT_SETTINGS, "voice", "Charon").voice, "Charon");
  assert.equal(withChoice(DEFAULT_SETTINGS, "voice", "Charon!").voice, "Kore");
  assert.equal(withChoice(DEFAULT_SETTINGS, "pace", "warp").pace, "normal");
  assert.equal(withChoice(DEFAULT_SETTINGS, "background", "dark").background, "dark");
});

test("the voice and the speed reach the daemon in one value", () => {
  assert.equal(socketVoice(DEFAULT_SETTINGS), "Kore:normal");
  assert.equal(socketVoice({ voice: "Fenrir", pace: "veryfast", background: "sea" }), "Fenrir:veryfast");
  assert.equal(socketVoice({ voice: "x", pace: "y", background: "z" }), "Kore:normal");
});

test("four female and four male voices, four speeds and seven backgrounds, in the daemon's names", () => {
  assert.deepEqual(VOICES.filter((voice) => voice.kind === "female").map((voice) => voice.id), ["Kore", "Aoede", "Leda", "Zephyr"]);
  assert.deepEqual(VOICES.filter((voice) => voice.kind === "male").map((voice) => voice.id), ["Charon", "Fenrir", "Puck", "Orus"]);
  assert.deepEqual(PACES, ["slow", "normal", "fast", "veryfast"]);
  assert.deepEqual(BACKGROUNDS.map((background) => background.id), ["plain", "aurora", "polarNight", "midnightSun", "nebula", "sea", "dark"]);
  const python = read("src/dotagent/voice/talk_choice.py");
  const quoted = (name) => [...python.match(new RegExp(`${name}[^=]*= \\(([^)]*)\\)`))[1].matchAll(/"(\w+)"/g)].map((found) => found[1]);
  assert.deepEqual(quoted("VOICES"), VOICES.map((voice) => voice.id));
  assert.deepEqual(quoted("PACES"), PACES);
});

test("reduced motion gives a still frame, and only the living backgrounds move otherwise", () => {
  for (const { id, living } of BACKGROUNDS) {
    assert.equal(backgroundMoves(id, true), false, `${id} moves under reduced motion`);
    assert.equal(backgroundMoves(id, false), living, id);
  }
  assert.equal(backgroundMoves("nobody", false), false);
  assert.deepEqual(BACKGROUNDS.filter((background) => !background.dark).map((background) => background.id), ["plain"]);
  assert.equal(backgroundIsDark("dark"), true);
  assert.equal(backgroundIsDark("plain"), false);
});

test("the stylesheet stills every layer under reduced motion", () => {
  const css = read("src/dotagent/server/static/css/app.css");
  const motion = css.slice(css.lastIndexOf("@media (prefers-reduced-motion: reduce)"));
  assert.match(motion, /\.call-backdrop > span \{\s*animation: none !important;/);
});

test("the words of the sheet are in both catalogues, Turkish apart from English", () => {
  const keys = ["talk.settings", "talk.settingsDone", "talk.voice", "talk.female", "talk.male", "talk.pace", "talk.background"];
  for (const pace of PACES) keys.push(`talk.pace.${pace}`);
  for (const { id } of BACKGROUNDS) keys.push(`talk.background.${id}`);
  for (const key of keys) {
    assert.ok(EN[key], `${key} has no English`);
    assert.ok(TR[key], `${key} has no Turkish`);
  }
  assert.equal(EN["talk.settings"], "Voice settings");
  assert.equal(TR["talk.settings"], "Ses ayarları");
});

// --- Contrast: the text and the ring over each background, in the worst case --------------------------------------

/** `#rrggbb` or `#rrggbbaa` as [r, g, b] and an alpha 0 to 1. */
function colour(hex) {
  const digits = hex.slice(1);
  return { rgb: [0, 2, 4].map((at) => Number.parseInt(digits.slice(at, at + 2), 16)), alpha: digits.length === 8 ? Number.parseInt(digits.slice(6, 8), 16) / 255 : 1 };
}

/** The colours of each background's rules in themes.css, where the call screen's colours are tokens: its base, and its
 * layers' colours in document order. */
function backgroundsOf(css) {
  const start = css.indexOf("The call screen's own colours (item 2767)");
  const section = css.slice(start).replace(/\/\*[\s\S]*?\*\//g, "");
  const found = {};
  for (const [, selector, body] of section.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    for (const [, id] of selector.matchAll(/\.call-backdrop\[data-backdrop="(\w+)"\]/g)) {
      found[id] ??= { base: null, layers: [] };
      const base = body.match(/--bd-base:\s*(#[0-9a-f]{6})/i);
      if (base) found[id].base = colour(base[1]).rgb;
      const painted = [...body.matchAll(/--bd-[\w-]*-bg:([^;]*);/g)].map((match) => match[1]).join(" ");
      // A layer of stars or snow is points of a pixel or two (every gradient of it is sized in px): left out.
      const gradients = [...painted.matchAll(/radial-gradient\(([^,]*?) at /g)].map((match) => match[1]);
      const points = gradients.length > 0 && gradients.every((size) => /^[\d.]+px [\d.]+px$/.test(size.trim()) && Number.parseFloat(size) <= 3);
      if (!points) for (const [hex] of painted.matchAll(/#[0-9a-f]{8}\b|#[0-9a-f]{6}\b/gi)) found[id].layers.push(colour(hex));
    }
  }
  return found;
}

/** The brightest colour a background can show at one spot: every layer of it laid over the same place. */
function brightest({ base, layers }) {
  return layers.reduce((under, layer) => composite(layer.rgb, layer.alpha, under), base);
}

const CSS = read("src/dotagent/server/static/css/themes.css");
const SHOWN = backgroundsOf(CSS);

/** The darkest dark-scheme value among the looks' `--name: light-dark(light, dark)` tokens. */
function darkestText(name) {
  const themes = read("src/dotagent/server/static/css/themes.css");
  const values = [...themes.matchAll(new RegExp(`--${name}:\\s*light-dark\\(#[0-9a-f]{6},\\s*(#[0-9a-f]{6})\\)`, "gi"))].map((match) => colour(match[1]).rgb);
  assert.ok(values.length > 0, `no --${name} in themes.css`);
  return values.reduce((worst, one) => (contrast(one, [0, 0, 0]) < contrast(worst, [0, 0, 0]) ? one : worst));
}

test("every living background and the dark one are in the stylesheet with a base colour", () => {
  for (const { id, dark } of BACKGROUNDS) {
    if (!dark) continue;
    assert.ok(SHOWN[id]?.base, `${id} has no --bd-base in the stylesheet`);
  }
  assert.deepEqual(SHOWN.dark.base, [0, 0, 0], "Dark is pure black");
  assert.deepEqual(SHOWN.dark.layers, []);
});

test("the text keeps its contrast over the brightest spot of every background", () => {
  const text = darkestText("text");
  const second = darkestText("text-2");
  for (const { id, dark } of BACKGROUNDS) {
    if (!dark) continue;
    const worst = brightest(SHOWN[id]);
    assert.ok(contrast(text, worst) >= 4.5, `${id}: the text's contrast is ${contrast(text, worst).toFixed(2)}`);
    assert.ok(contrast(second, worst) >= 4.5, `${id}: the second text's contrast is ${contrast(second, worst).toFixed(2)}`);
  }
});

test("the state ring's line keeps its contrast over the brightest spot of every background", () => {
  const ring = CSS.match(/--call-ring-line:\s*(#[0-9a-f]{8})/i);
  assert.ok(ring, "no --call-ring-line in the stylesheet");
  const line = colour(ring[1]);
  for (const { id, dark } of BACKGROUNDS) {
    if (!dark) continue;
    const worst = brightest(SHOWN[id]);
    const seen = composite(line.rgb, line.alpha, worst);
    assert.ok(contrast(seen, worst) >= 3, `${id}: the ring's contrast is ${contrast(seen, worst).toFixed(2)}`);
  }
});

test("the phone offers the same names, in the same order", () => {
  const swift = read("ios/Next/Data/TalkSettings.swift");
  // The enum's cases in the file's order, each as its raw value (`case veryFast = "veryfast"`, else the case's name).
  const cases = (name) => {
    const body = swift.match(new RegExp(`enum ${name}[^{]*\\{([\\s\\S]*?)\\n\\}`))[1];
    return [...body.matchAll(/^ {4}case (\w+)(?: = "(\w+)")?$/gm)].map((found) => found[2] ?? found[1]);
  };
  assert.deepEqual(cases("TalkVoice"), VOICES.map((voice) => voice.id));
  assert.deepEqual(cases("TalkPace"), PACES);
  assert.deepEqual(cases("TalkBackground"), BACKGROUNDS.map((background) => background.id));
});

test("the phone's female voices are the web's", () => {
  const swift = read("ios/Next/Data/TalkSettings.swift");
  const female = swift.match(/case ([\w, .]+): true/)[1].split(",").map((name) => name.trim().replace(/^\./, ""));
  assert.deepEqual(
    female,
    VOICES.filter((voice) => voice.kind === "female").map((voice) => voice.id.toLowerCase()),
  );
});
