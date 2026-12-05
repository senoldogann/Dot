// The composer's one button, as Dot Next decides it (`composerButtons` in ios/DotEngine/Sources/DotEngine/Sync/ChatRules.swift,
// item 2664): Stop over an empty box while the run works; the words then go the follow-up setting's way, the other way
// beside it; words with no run at work are sent; an edit of a queued message is confirmed. The glyph and the words are
// the phone's (`ComposerButton`, `composerActionWords` and `followUpTitle` in ios/Next/App/Words.swift). Pure, so that
// it runs under Node without a page.

import { t } from "./i18n.js";

/** What a press of the composer's button does: the phone's `ComposerAction`. */
export const COMPOSER_ACTIONS = ["send", "queue", "steer", "stop", "confirmEdit"];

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
 * The composer's button and the other way to send (`composerButtons` on the phone): `primary` the press, `alternate`
 * the other way while a run works and the box has words, else null, and `enabled` whether a press does anything.
 * @param {{ hasContent: boolean, runActive: boolean, followUp: "queue" | "steer", editing: boolean }} now
 * @returns {{ primary: string, alternate: string | null, enabled: boolean }}
 */
export function composerButtons({ hasContent, runActive, followUp, editing }) {
  if (editing) {
    return { primary: "confirmEdit", alternate: null, enabled: hasContent };
  }
  if (runActive) {
    if (!hasContent) {
      return { primary: "stop", alternate: null, enabled: true };
    }
    return followUp === "queue"
      ? { primary: "queue", alternate: "steer", enabled: true }
      : { primary: "steer", alternate: "queue", enabled: true };
  }
  return { primary: "send", alternate: null, enabled: hasContent };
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

/** A way to send a follow-up's name in the button's menu (`followUpTitle`). */
export function followUpTitle(way) {
  return way === "steer" ? t("composer.steerNow") : t("composer.queueFollowUp");
}

/** What a way to send a follow-up does, under its name (`followUpDetail`). */
export function followUpDetail(way) {
  return way === "steer" ? t("composer.steerNowHint") : t("composer.queueFollowUpHint");
}
