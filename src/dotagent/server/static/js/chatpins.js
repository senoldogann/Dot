// The browser's pins for bot and group rows. A chat's own pin is separate and stays on the daemon.

import { readPref, writePref } from "./prefs.js";

const KEY = "dot.pinnedBots";
export const CHAT_PINS_CHANGED = "dot:chat-pins-changed";

/** @returns {string[]} */
export function chatPins() {
  try {
    const saved = JSON.parse(readPref(KEY) ?? "[]");
    return Array.isArray(saved) ? saved.filter((id) => typeof id === "string") : [];
  } catch {
    return [];
  }
}

export function toggleChatPin(id) {
  const pins = chatPins();
  writePref(KEY, JSON.stringify(pins.includes(id) ? pins.filter((each) => each !== id) : [...pins, id]));
  window.dispatchEvent(new Event(CHAT_PINS_CHANGED));
}
