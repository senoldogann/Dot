// The composer's one button, as Dot Next decides it (`composerButtons` in ios/DotEngine/Sources/DotEngine/Sync/ChatRules.swift,
// items 2664 and 2982): Stop over an empty box while the run works (item 2982, the owner's decision of 2026-12-09: the run's
// Stop is the composer's send again, and the live status line has none); the words, as soon as there are some, are a
// Send that steers the run (item 2772: a message sent while a run works is a steer, the owner's decision of
// 2026-12-07), or, for a run that takes no steer, wait in the chat's queue; an edit of a queued message is
// confirmed. The glyph and the words are the
// phone's (`ComposerButton` and `composerActionWords` in ios/Next/App/Words.swift). Pure, so that it runs under Node
// without a page.

import { t } from "./i18n.js";

/** @typedef {"send" | "queue" | "steer" | "stop" | "confirmEdit"} ComposerAction What a press of the composer's button does: the phone's `ComposerAction`. */

// The phone's SF Symbols as roadmap/2658.md maps them: arrow.up, stop.fill and checkmark have their web marks already;
// text.line.last.and.arrowtriangle.forward and arrow.turn.down.right have no mark of the web's own yet, so they are
// drawn as `queue` and `steer` in icons.js.
const GLYPHS = {
  send: "arrowUp",
  queue: "queue",
  steer: "steer",
  stop: "stop",
  confirmEdit: "check",
};

/**
 * The composer's button (`composerButtons` on the phone): `primary` the press and `enabled` whether a press does anything.
 * @param {{ hasContent: boolean, runActive: boolean, followUp: "queue" | "steer", editing: boolean }} now
 * @returns {{ primary: string, enabled: boolean }}
 */
export function composerButtons({ hasContent, runActive, followUp, editing }) {
  if (editing) {
    return { primary: "confirmEdit", enabled: hasContent };
  }
  if (runActive && !hasContent) {
    return { primary: "stop", enabled: true };
  }
  // Words over a run at work are a Send: they steer the run, or wait in the queue of a run another process drives.
  return { primary: runActive && followUp === "queue" ? "queue" : "send", enabled: hasContent };
}

/** The icon of an action of the button. */
export function composerActionGlyph(action) {
  return GLYPHS[action] ?? GLYPHS.send;
}

/** What the button does, as its name for a screen reader and its tooltip say it (`composerActionWords`). */
export function composerActionWords(action) {
  switch (action) {
    case "queue":
      return t("composer.queue");
    case "steer":
      return t("composer.steer");
    case "stop":
      return t("composer.stop");
    case "confirmEdit":
      return t("composer.saveQueued");
    default:
      return t("composer.send");
  }
}
