// The banner over Watch's live screen (item 2936): while the Mac's screen is watched, a question or a hand-off from Dot
// (a card that waits on the owner) says so, with its one line, instead of staying unseen in another view; a tap opens
// its card over the screen, which stays open behind it. A step that needs nothing from the owner shows none.

import { withoutPolicyReason } from "./approvalwords.js";
import { el } from "./dom.js";
import { t } from "./i18n.js";

const LINE_CHARS = 90;
const BUZZ_MS = 40;

/**
 * The one line a card of the owner's says: a question's own words, or the step's without the policy's reason, the first
 * line of it, cut to a banner's width.
 * @param {{ summary: string, severity: string, args?: Record<string, unknown> | null }} record
 */
export function askLine(record) {
  const question = record.severity === "question" && typeof record.args?.question === "string" ? record.args.question : "";
  const words = question !== "" ? question : withoutPolicyReason(record.summary);
  const line = (words.split(/\r\n|[\n\r]/).find((part) => part.trim() !== "") ?? "").replace(/\s+/g, " ").trim();
  return line.length > LINE_CHARS ? `${line.slice(0, LINE_CHARS - 1)}…` : line;
}

/**
 * The cards that wait on the owner, newest first: the approvals the daemon lists as pending are all of them, so a step
 * the policy let through, or the review model answered, is never among them.
 * @template {{ status: string, created_at?: number }} T
 * @param {readonly T[]} records
 * @returns {T[]}
 */
export function waitingOnOwner(records) {
  return records.filter((record) => record.status === "pending").sort((a, b) => (b.created_at ?? 0) - (a.created_at ?? 0));
}

/**
 * What the banner shows for the pending approvals `records`, given the ids of the cards the page has already read
 * (`known`, null before its first read): the newest card, its line, how many more wait, and whether to buzz, which only
 * a card that came while the banner was open does: not one already there at the first read, nor an older one that
 * becomes the newest when the newest is answered.
 * @param {readonly any[]} records
 * @param {ReadonlySet<string> | null} known
 */
export function bannerOf(records, known) {
  const waiting = waitingOnOwner(records);
  const newest = waiting[0] ?? null;
  return newest === null
    ? { newest, line: "", more: 0, buzz: false }
    : { newest, line: askLine(newest), more: waiting.length - 1, buzz: known !== null && !known.has(newest.id) };
}

/**
 * The banner: `element` to put over the screen, and `update(records)` to call with the pending approvals each time they
 * change. `onOpen(record)` shows the card of the newest.
 * @param {{ onOpen: (record: any) => void }} options
 */
export function createAskBanner({ onOpen }) {
  const text = el("span", { class: "watch-ask-line" });
  const more = el("span", { class: "watch-ask-more" });
  const button = el("button", { class: "watch-ask", type: "button", hidden: true, "aria-live": "polite" }, el("span", { class: "watch-ask-title" }, t("watch.dotNeedsYou")), text, more);
  let newest = null;
  /** @type {Set<string> | null} */
  let known = null;
  button.addEventListener("click", () => {
    if (newest !== null) {
      onOpen(newest);
    }
  });
  return {
    element: button,
    /** @param {readonly any[]} records */
    update(records) {
      const next = bannerOf(records, known);
      newest = next.newest;
      button.hidden = newest === null;
      text.textContent = next.line;
      more.textContent = next.more > 0 ? t("watch.askMore", { count: next.more }) : "";
      if (next.buzz && typeof navigator.vibrate === "function") {
        navigator.vibrate(BUZZ_MS);
      }
      known = new Set([...(known ?? []), ...waitingOnOwner(records).map((record) => record.id)]);
    },
  };
}
