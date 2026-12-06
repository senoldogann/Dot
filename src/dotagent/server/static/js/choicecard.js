// The choice card of the conversation (item 2457, the owner's screenshots of another assistant, 2026-12-02): a question
// Dot asked while its run works, with options to pick one of, stands in the conversation where it was asked rather than
// in the panel at the composer's place. Its question and an ✕, its options lettered A, B, C, and under it "Or answer in
// the chat below". A tap answers at once, while the run goes on; the ✕ dismisses it, and the run is told to pick itself
// (`RunManager._tell_dismissed`). Answered, the card folds to its question and the option chosen, its letter filled;
// dismissed, to its question and "Skipped". Its other ends (item 2683, cardstate.js): answered by a message written in the
// chat instead, it folds to "Answered in the chat"; asked again, to "Replaced", the new card below it; closed by the run,
// to "No longer needed" and the run's reason. The questions a finish leaves as its run ends, and a question with no
// options or with several to choose, stay the panel's (asksdock.js).

import { api } from "./api.js";
import { choiceText, questionOptions } from "./approvals.js";
import { CHAT_DECIDER, cardState } from "./cardstate.js";
import { el } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { viaOutbox } from "./outbox.js";
import { toastError } from "./ui.js";

const LETTERS = "ABCDEFGHIJKL";

/**
 * Whether `approval` is drawn as the conversation's choice card: a question asked while its run worked (`mid_run`, which
 * ask_user marks), with options, of which one is chosen.
 * @param {{ severity: string, args: Record<string, unknown> }} approval
 */
export function isChoiceQuestion(approval) {
  return approval.severity === "question" && approval.args.mid_run === true && approval.args.multiple !== true && questionOptions(approval.args).length > 0;
}

/**
 * The card of `approval`, a question `isChoiceQuestion` holds, in the chat `chat`. `settle(status, note, decidedBy)`
 * folds it to what was decided, here or on another screen, and by whom (`cardState`).
 * @param {{ approval: { id: string, runId: string, args: Record<string, unknown>, summary: string }, chat: string | null }} given
 * @returns {{ node: HTMLElement, settle: (status: string, note: string, decidedBy: string | null) => void }}
 */
export function choiceCard({ approval, chat }) {
  const options = questionOptions(approval.args);
  const question = typeof approval.args.question === "string" ? approval.args.question : approval.summary;
  const node = el("div", { class: "choice-card", role: "group", "aria-label": question, dataset: { approval: approval.id } });
  let busy = false;

  async function decide(approve, note) {
    if (busy) {
      return;
    }
    busy = true;
    node.querySelectorAll("button").forEach((button) => {
      button.disabled = true;
    });
    const path = `/approvals/${approval.id}/decision`;
    const body = { approve, note };
    try {
      const decided = await viaOutbox({ kind: "answer", chat: chat ?? approval.runId, method: "POST", path, body }, () => api.post(path, body));
      if (decided !== null && typeof decided === "object" && "kept" in decided) {
        // With no link the answer waits and is sent once the link is back (item 1523): the card says what was picked.
        settle(approve ? "approved" : "denied", note, null);
        return;
      }
      settle(decided.status, typeof decided.note === "string" ? decided.note : note, typeof decided.decided_by === "string" ? decided.decided_by : null);
      // The page that holds the card goes on at the run the answer started, when the run that asked has ended.
      node.dispatchEvent(new CustomEvent("choiceanswered", { bubbles: true, detail: decided }));
    } catch (error) {
      busy = false;
      node.querySelectorAll("button").forEach((button) => {
        button.disabled = false;
      });
      toastError(error);
    }
  }

  function letter(index, picked) {
    return el("span", { class: `choice-card-letter${picked ? " picked" : ""}`, "aria-hidden": "true" }, LETTERS[index] ?? String(index + 1));
  }

  function head(withClose) {
    const close = withClose
      ? el("button", { class: "choice-card-close", type: "button", "aria-label": t("choicecard.dismiss"), title: t("choicecard.dismiss") }, icon("x"))
      : null;
    close?.addEventListener("click", () => decide(false, ""));
    return el("div", { class: "choice-card-head" }, el("span", { class: "choice-card-question" }, question), close);
  }

  function renderOpen() {
    node.className = "choice-card";
    const rows = options.map((option, index) => {
      const row = el("button", { class: "choice-card-option", type: "button", dataset: { label: option.label } }, letter(index, false), choiceText(option));
      row.addEventListener("click", () => decide(true, option.label));
      return row;
    });
    node.replaceChildren(
      el("div", { class: "choice-card-box" }, head(true), el("div", { class: "choice-card-options" }, rows)),
      el("div", { class: "choice-card-hint" }, t("choicecard.orAnswerInTheChat")),
    );
  }

  /** @param {string} answer @param {string | null} decidedBy */
  function answeredRow(answer, decidedBy) {
    const at = options.findIndex((option) => option.label === answer);
    if (at >= 0) {
      return el("div", { class: "choice-card-chosen" }, letter(at, true), el("span", null, options[at].label));
    }
    if (decidedBy === CHAT_DECIDER) {
      // A message written in the chat instead of a tap (item 2683): the message stands below, in the conversation.
      return el("div", { class: "choice-card-chosen" }, el("span", { class: "choice-card-letter picked", "aria-hidden": "true" }, icon("message")), el("span", null, t("choicecard.answeredInChat")));
    }
    // Their own words, written in the panel or on another screen.
    return el("div", { class: "choice-card-chosen" }, el("span", { class: "choice-card-letter picked", "aria-hidden": "true" }, icon("pencil")), el("span", null, answer));
  }

  /** @param {string} status @param {string} note @param {string | null} decidedBy */
  function settle(status, note, decidedBy) {
    busy = true;
    const state = cardState(status, decidedBy);
    node.className = "choice-card folded";
    node.dataset.state = state;
    const reason = note.trim();
    /** @type {Record<Exclude<import("./cardstate.js").CardState, "open">, () => HTMLElement>} */
    const rows = {
      answered: () => answeredRow(reason, decidedBy),
      skipped: () => el("div", { class: "choice-card-chosen skipped" }, t("choicecard.skipped")),
      replaced: () => el("div", { class: "choice-card-chosen skipped" }, t("choicecard.replaced")),
      closed: () => el("div", { class: "choice-card-chosen skipped" }, reason === "" ? t("choicecard.closed") : t("choicecard.closedBecause", { reason })),
      expired: () => el("div", { class: "choice-card-chosen skipped" }, t("choicecard.expired")),
    };
    if (state === "open") {
      throw new Error(`the choice card ${approval.id} was settled while it is still open`);
    }
    node.replaceChildren(el("div", { class: "choice-card-box" }, head(false), rows[state]()));
  }

  renderOpen();
  return { node, settle };
}
