// The messages of a conversation that more than one view draws: what the user wrote, and how a run ended with Dot's answer.

import { dateTimeFull, duration, el, messageTime, setText } from "./dom.js";
import { actorFace } from "./actors.js";
import { answerWords } from "./answerwords.js";
import { attentionBlock, needsBlock } from "./attentionblock.js";
import { api } from "./api.js";
import { sentFiles, sentPictures } from "./attachments.js";
import { copyButton } from "./copybutton.js";
import { isCutOffResult, isStoppedResult, runFailure } from "./errors.js";
import { faceStateAtEnd } from "./face.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { sentPicks } from "./picks.js";
import { prose } from "./prose.js";
import { quoteButton, splitQuote } from "./quotebutton.js";
import { routineTitle, shortTitle } from "./routinewords.js";
import { readAloudButton } from "./readaloud.js";
import { loopRhythm, onceAt } from "./rhythm.js";
import { asksWhileUnverified } from "./runoutcome.js";

/** @type {Record<string, { label: import("./i18n.js").WordKey, empty: import("./i18n.js").WordKey }>} */
const OUTCOMES = {
  done: { label: "outcome.done", empty: "outcome.doneEmpty" },
  failed: { label: "outcome.failed", empty: "outcome.failedEmpty" },
  cancelled: { label: "outcome.cancelled", empty: "outcome.cancelledEmpty" },
  // A run that did what it could and stopped for what only the owner gives (item 1061): it is stored failed, and it
  // said what it needs.
  waiting: { label: "outcome.waiting", empty: "outcome.waitingEmpty" },
  // A run stored failed because an act of it was never seen to hold (item 2096): its work may be there, unchecked.
  unverified: { label: "outcome.unverified", empty: "outcome.unverifiedEmpty" },
  // An end the goal check did not accept, not verified too, each with its cause (item 2502, `runoutcome.js`).
  unmet: { label: "outcome.unverified", empty: "outcome.unmetEmpty" },
  refused: { label: "outcome.unverified", empty: "outcome.checkRefusedEmpty" },
  malformed: { label: "outcome.unverified", empty: "outcome.malformedEmpty" },
  unavailable: { label: "outcome.unverified", empty: "outcome.checkUnavailableEmpty" },
  // A run whose answer stands and that did not deliver an outcome the owner asked for, a plan's page (item 2581).
  partial: { label: "outcome.partial", empty: "outcome.partialEmpty" },
};

/** The attention line over a not verified or partly done answer, by its cause; the phone's run end card says the same
 * (`RunEndCards.swift`).
 * @type {Record<string, import("./i18n.js").WordKey>} */
const UNVERIFIED_ALERTS = {
  partial: "outcome.partialAlert",
  unverified: "outcome.unverifiedAlert",
  unmet: "outcome.unmetAlert",
  refused: "outcome.checkRefusedAlert",
  malformed: "outcome.malformedAlert",
  unavailable: "outcome.checkUnavailableAlert",
};

export { outcomeOf } from "./runoutcome.js";

/** What a run said, as it ended, it needs from the owner, after its answer: the one place a turn says its ask (item 2776).
 * `outcome` is how the run ended as `outcomeOf` says it: one that ended not verified or partly done holds both pieces of
 * information in this one block, its status as the title over the ask (item 2837), where it had two. */
export function needsAside(needs, outcome = "") {
  return asksWhileUnverified(outcome, needs)
    ? attentionBlock({ title: t(UNVERIFIED_ALERTS[outcome]), words: needs, iconName: "alert" })
    : needsBlock(needs);
}

// The line over an answer that did not end done: what went wrong. A run that waits on the owner has no line over its
// answer: the answer's foot says "Waiting on you" in small muted words and the attention block after it says the ask,
// once (item 2776). A run that ended not verified and asks the owner for something has none either: the one block after
// the answer says both (item 2837).
function outcomeAlert(status, needs) {
  if (status === "failed") {
    return el("div", { class: "answer-alert" }, icon("alert"), el("strong", null, t("outcome.failedAlert")));
  }
  const unverified = UNVERIFIED_ALERTS[status];
  if (unverified !== undefined && !asksWhileUnverified(status, needs)) {
    return attentionBlock({ title: t(unverified), iconName: "alert" });
  }
  return null;
}

/** The words of a run its model service stopped or the harness ended (`runFailure`): what stopped, that what was done stays, what the
 * owner can do, and the service's own words, a link of theirs among them, under a closed Details. */
function serviceStopped(failure) {
  return [
    el("div", { class: "answer-alert" }, icon("alert"), el("strong", null, failure.title)),
    el("div", { class: "prose answer-service" }, el("p", null, failure.next), el("p", { class: "muted" }, t("errors.serviceKept"))),
    el("details", { class: "error-details answer-service-details" }, el("summary", null, t("errors.details")), prose(failure.details)),
  ];
}

/** When a message was sent or an answer came, in sight; `title` says more where the pointer rests. */
function stamp(ts, title) {
  return el("time", { class: "message-time", datetime: new Date(ts * 1000).toISOString(), title }, messageTime(ts));
}

// `editFromHere()` asks whether to rewind the chat to before the message and does what the owner chose (item 282); it
// resolves once that is done or dropped, and the button waits meanwhile.
function editFromHereButton(editFromHere) {
  const button = el(
    "button",
    {
      class: "btn ghost sm icon-only",
      type: "button",
      title: t("messages.editFromHere"),
      "aria-label": t("messages.editFromHere"),
      onclick: () => {
        button.disabled = true;
        editFromHere().finally(() => {
          button.disabled = false;
        });
      },
    },
    icon("undo"),
  );
  return button;
}

// "New chat from here" (item 2862): `branch()` makes a chat of its own from this answer and opens it, and resolves once
// that is done or failed; the button waits meanwhile.
function branchChatButton(branch) {
  const button = el(
    "button",
    {
      class: "btn ghost sm icon-only branch-chat",
      type: "button",
      title: t("messages.newChatFromHere"),
      "aria-label": t("messages.newChatFromHere"),
      dataset: { testid: "new-chat-from-here" },
      onclick: () => {
        button.disabled = true;
        branch().finally(() => {
          button.disabled = false;
        });
      },
    },
    icon("branch"),
  );
  return button;
}

// How long after it was sent a message still rises into its place as it is drawn (item 1205): the one just sent
// does, and a chat opened later draws its messages still.
const JUST_SENT_S = 5;

/** Whether a message sent at `sentAt` (seconds) is one just sent at `now` (seconds). */
function justSent(sentAt, now) {
  return now - sentAt < JUST_SENT_S;
}

/**
 * The quote a sent message starts with, as the phone's QuoteBlock, and the bubble of the words after it. A message
 * with no quote is the bubble alone. The quote is not part of the bubble, so a hold's "Select text" selects the words.
 * @param {string} text
 */
function quotedBubble(text) {
  const split = splitQuote(text);
  return [
    split.quote === null
      ? null
      : el(
          "div",
          { class: "message-quote", "aria-label": t("messages.quoted", { quote: split.quote }) },
          el("span", { class: "message-quote-bar", "aria-hidden": "true" }),
          el("span", { class: "message-quote-text" }, split.quote),
        ),
    el("div", { class: "bubble user" }, prose(split.words)),
  ];
}

/**
 * What the user wrote, as a bubble on the right, the pictures that came with it (`files`, as the timeline has them) as
 * small squares over it, its other files under it, and under them (item 205): when it was sent (`sentAt`), a copy of it
 * as it was written and, unless `editFromHere` is null, Edit from here, which rewinds the chat to before it (item 282).
 * The foot shows once the turn has its answer: a run at work keeps it back (`.run-working`, `.turn-working`). The text
 * reads as markdown, as an answer does (item 206). Quote, then Copy the text, then Edit from here: the phone's menu.
 */
export function userMessage({ text, sentAt, files, editFromHere, id = null }) {
  // The words of the message as they stand now: a spoken one grows while the owner talks (`showHeardWords`), and its
  // Copy and Quote take the words it has when they are pressed.
  const words = () => heardWords.get(message) ?? text;
  const message = el(
    "div",
    {
      class: justSent(sentAt, Date.now() / 1000) ? "user-message fresh" : "user-message",
      dataset: id === null ? null : { message: id },
    },
    sentPictures(files),
    ...quotedBubble(text),
    sentFiles(files),
    el(
      "div",
      { class: "message-foot" },
      stamp(sentAt, dateTimeFull(sentAt)),
      quoteButton(words),
      copyButton(words, t("messages.copyMessage")),
      editFromHere === null ? null : editFromHereButton(editFromHere),
    ),
  );
  markJoins(message);
  return message;
}

// The words a spoken message has heard so far (item 2887), by its element.
const heardWords = new WeakMap();

/**
 * The owner's words in a call, as they are heard (item 2887): the bubble of the message `message` (a `userMessage`) reads
 * `text`, the whole line so far, as a typed message does, and its Copy and Quote take it. A line that settles says the
 * same again with its last words.
 * @param {Element} message
 * @param {string} text
 */
export function showHeardWords(message, text) {
  const bubble = message.querySelector(".bubble.user");
  if (bubble === null || text.trim() === "" || heardWords.get(message) === text) {
    return;
  }
  heardWords.set(message, text);
  bubble.querySelector(".prose")?.replaceWith(prose(text));
}

/**
 * Whether the user's message `message` can join the one under it on a touch screen (item 1205): nothing stands between
 * its bubble and its foot and no reaction stands on it. It is said on the message (`data-joins`) whenever what it holds
 * changes, for app.css to read with sibling selectors: a `:has()` over the message there cost every change of the page a
 * style pass (item 2202). Every change of what a message holds (a reaction, its files, its picks) calls it again.
 * @param {Element} message
 */
function markJoins(message) {
  const plain = message.querySelector(".reaction-chip, .dot-reaction") === null && message.querySelector(":scope > .bubble.user + .message-foot") !== null;
  message.toggleAttribute("data-joins", plain);
}

/**
 * A message just sent that Dot has not taken yet (item 1999, DotNext's items 1919 and 1927): the bubble at once, as it
 * will stand, a quiet "Pending" at its right edge, and under it the agent's typing dots and "Starting…", so the chat
 * moves the moment the send is pressed rather than when the run's first event comes. The page Dot's answer opens draws
 * the message itself; a send that fails takes this away and gives the words back to the box. `pictures` is the node of
 * its pictures (`attachments.sentTiles`), or null; `cancel`, while they upload, what its Cancel upload does, or null.
 */
export function pendingMessage(text, pictures, cancel) {
  return el(
    "div",
    { class: "pending-send", dataset: { pending: "" } },
    el(
      "div",
      { class: "user-message fresh" },
      // Its pictures stand over it at once, as they will once Dot has them, a ring on each still going up (item 2109).
      pictures,
      ...quotedBubble(text),
      el(
        "div",
        { class: "pending-note" },
        t("messages.pending"),
        // While its files go up, the owner can stop it: the words and the files go back to the box (item 2109).
        cancel === null ? null : el("button", { class: "btn ghost sm pending-cancel", type: "button", onclick: cancel }, t("attachments.cancelUpload")),
      ),
    ),
    el(
      "div",
      { class: "starting-line", role: "status" },
      el("span", { class: "typing-dots", "aria-hidden": "true" }, el("span"), el("span"), el("span")),
      el("span", { class: "work-status-words" }, t("messages.starting")),
    ),
  );
}

// The automations of each chat, read once per page for the titles of its routines' messages.
const chatSchedules = new Map();

/** The message a routine sent into the chat `threadId` (owner 2026-11-27, after T3's "Automation" row): one compact row
 * on your side, the calendar-clock mark, "Routine", the routine's title cut at its end and a chevron that unfolds the
 * whole message. Never your bubble: you did not write it. The title is the words' first sentence until the chat's
 * schedules are read, then the schedule's name. */
export function routineMessage({ goal, threadId }) {
  const title = el("span", { class: "routine-title" }, shortTitle(goal));
  const node = el(
    "details",
    { class: "routine" },
    el(
      "summary",
      { class: "routine-head" },
      el("span", { class: "routine-mark", "aria-hidden": "true" }, icon("calendarClock")),
      el("span", { class: "routine-label" }, t("messages.routine")),
      title,
      el("span", { class: "chev" }, icon("chevron")),
    ),
    el("div", { class: "routine-prompt" }, prose(goal)),
  );
  if (!chatSchedules.has(threadId)) {
    chatSchedules.set(threadId, api.get(`/threads/${encodeURIComponent(threadId)}/automations`));
  }
  chatSchedules
    .get(threadId)
    .then((schedules) => setText(title, routineTitle(goal, schedules)))
    .catch((error) => {
      // The title stays the words' first sentence, the rule's own last choice; the failed read is logged, and the run
      // page's Automations panel says it where there is one.
      chatSchedules.delete(threadId);
      console.error("the chat's schedules could not be read for a routine's title", { threadId, error });
    });
  return el("div", { class: "routine-message" }, node);
}

/** When a schedule a run made runs, in words: its rhythm from the cron ("on Mondays at 09:00"), a one-time one's time
 * from `run_at` ("today at 18:53"); an event written before item 1178 has no `run_at` and keeps the daemon's own words
 * (`when`). */
function madeWhen(made) {
  if (typeof made.cron === "string") {
    return loopRhythm(made.cron) ?? t("messages.scheduleRepeating");
  }
  return typeof made.run_at === "number" ? onceAt(made.run_at, Date.now() / 1000) : String(made.when ?? "");
}

/** The line a schedule a run made leaves in the conversation (items 665, 1178 and 1179): one quiet line, as a change
 * of the memory is, the calendar, the schedule's name (cut with an ellipsis where the line is short) and when it runs;
 * it leads to the schedule in Settings › Scheduled tasks, and its tooltip and its name to a screen reader say "Schedule made".
 * `made` is the `schedule_made` event's data. */
export function scheduleLine(made) {
  const when = madeWhen(made);
  const label = when === "" ? t("messages.scheduleLabelBare", { name: made.name }) : t("messages.scheduleLabel", { name: made.name, when });
  return el(
    "a",
    { class: "note schedule-line schedule-made-line", href: `#/settings/schedules?schedule=${encodeURIComponent(made.schedule_id)}`, title: label, "aria-label": label },
    icon("calendar"),
    el(
      "span",
      { class: "schedule-made-words" },
      el("strong", { class: "schedule-made-name" }, made.name),
      when === "" ? null : el("span", { class: "schedule-made-when" }, `\u00a0· ${when}`),
    ),
  );
}

/** The line a message sent while the chat worked leaves in it when it was a request of its own and started at once
 * in a chat of its own (item 915): what it asked, and the way to that chat. `started` is the `started_beside` event's
 * data. */
export function besideLine(started) {
  return el(
    "a",
    { class: "note schedule-line beside-line", href: `#/runs/${encodeURIComponent(started.run_id)}` },
    icon("branch"),
    el("span", null, el("span", { class: "schedule-made" }, t("messages.startedBeside")), " ", el("strong", null, started.text)),
  );
}

/** The line a run's `scope_add` leaves in the chat (item 2215): the program and the hosts it added, which the port scan
 * and the form check may now test, and Remove, which takes those hosts back out of the program's scope (a scope left
 * with no host goes with them). `added` is the `scope_added` event's data. */
export function scopeLine(added) {
  const hosts = Array.isArray(added.hosts) ? added.hosts : [];
  const label = t("messages.scopeAdded", { program: added.program, hosts: hosts.join(", ") });
  const state = el("span", { class: "scope-line-state", role: "status" });
  const remove = el("button", { class: "btn ghost sm scope-line-remove", type: "button", "aria-label": t("messages.scopeRemoveLabel", { program: added.program }) }, t("messages.scopeRemove"));
  remove.addEventListener("click", async () => {
    remove.disabled = true;
    try {
      const done = await api.post("/recon/scopes/remove-hosts", { program: added.program, hosts });
      remove.remove();
      setText(state, done.removed.length === 0 ? t("messages.scopeAlreadyRemoved") : t("messages.scopeRemoved"));
    } catch (error) {
      remove.disabled = false;
      setText(state, t("messages.scopeRemoveFailed", { why: error instanceof Error ? error.message : String(error) }));
    }
  });
  return el(
    "div",
    { class: "note schedule-line scope-line", title: label },
    icon("shield"),
    el(
      "span",
      { class: "scope-line-words" },
      el("span", { class: "schedule-made" }, t("messages.scopeAddedLead")),
      " ",
      el("strong", null, added.program),
      el("span", { class: "scope-line-hosts" }, ` — ${hosts.join(", ")}`),
    ),
    remove,
    state,
  );
}

/** The line a note from another chat leaves in this one (item 957): what a run of Dot's at work there told the run at
 * work here, and the way to that chat. The words are Dot's, never yours. `noted` is the `chat_note` event's data. */
export function chatNoteLine(noted) {
  return el(
    "a",
    { class: "note schedule-line chat-note-line", href: `#/runs/${encodeURIComponent(noted.from_run_id)}` },
    icon("message"),
    el("span", null, el("span", { class: "schedule-made" }, t("messages.noteFromChat")), " ", noted.text),
  );
}

// What each reaction of Dot's on a message of yours says, for its tooltip and a screen reader (item 664). The 👋 is the
// run's "seen": it read the message you sent as it worked (item 2945).
/** @type {Record<string, import("./i18n.js").WordKey>} */
const DOT_REACTION_WORDS = { "👍": "messages.reactionUnderstood", "👀": "messages.reactionLooking", "👋": "messages.reactionSeen" };

/** Dot's reaction `reaction` on the message `message` (a `userMessage`, item 664): a small round badge on the corner of
 * its bubble, as a chat shows one. A second one takes the first one's place. Its name says what it means, the same on
 * the run's page and on an earlier turn, whose agent the page may not know by name. */
export function showDotReaction(message, reaction) {
  const words = DOT_REACTION_WORDS[reaction];
  if (words === undefined) {
    return;
  }
  const label = t("messages.reacted", { reaction, words: t(words) });
  const badge = el("span", { class: "dot-reaction", role: "img", "aria-label": label, title: label }, reaction);
  const bubble = message.querySelector(".bubble.user");
  message.querySelector(".dot-reaction")?.remove();
  bubble?.append(badge);
  markJoins(message);
}

/** The files that came with the message `message` (a `userMessage`), once they are known: its pictures over its bubble,
 * the other files over its foot. */
export function showMessageFiles(message, files) {
  message.querySelector(".bubble.user").before(...nodes(sentPictures(files)));
  message.querySelector(".message-foot").before(...nodes(sentFiles(files)));
  markJoins(message);
}

/** A node as a list of nodes to insert: none for null. */
function nodes(node) {
  return node === null ? [] : [node];
}

/** What the owner picked for the message `message` in the composer (item 318; `picks`, a `picks` event's data), once
 * it is known: words at the head of its text, in their colours (item 858); a message whose text opens with no
 * paragraph (a list, a quote, code) has them on a line of their own over it. */
export function showMessagePicks(message, picks) {
  const text = message.querySelector(".bubble.user .prose");
  if (text === null) {
    message.querySelector(".message-foot").before(sentPicks(picks));
    markJoins(message);
    return;
  }
  const opening = text.firstElementChild;
  const words = sentPicks(picks, true);
  if (opening instanceof HTMLParagraphElement) {
    opening.prepend(words, " ");
  } else {
    text.prepend(el("p", null, words));
  }
}

/**
 * How a run ended, as the actor's answer: the face of `actorId` (an agent id, a run id, or "dot") on the left, the answer
 * itself or why there is none, then one line with a copy of it, a speaker that reads it aloud (item 574; where the browser
 * can speak), the button of the reactions with the chips of those that stand (item 586; where `reactions` is given and
 * `runId` is the run the answer is of), when it ended, the outcome and how long the run took. `startedAt` is null when
 * the start of the run is not known; `href` leads to the run itself (null when the reader is there). `readNow` says the
 * answer has just come in, to be read aloud as it appears when Settings › General says so. `stoppedWords` are the words a
 * run the owner stopped had streamed and not finished: they stay as its answer, with a note that it was stopped.
 * `errored` says the run's end carried an error of the daemon's, whose words then stand under Details (true), or did not (false);
 * null, the default, when the page does not know (a run read again), and the shape of the words tells (`runFailure`).
 * `needs` is what the run asks of the owner, "" for nothing: a run not verified that asks leaves its status to the block
 * after the answer (`needsAside`), which says both (item 2837). `branch` is what starts a new chat from this answer (item
 * 2862), null where it cannot (a run that did not finish, a helper's): its button stands after the speaker.
 */
export function answerMessage({ actorId, status, text, endedAt, startedAt, href, readNow = false, reactions = null, runId = null, stoppedWords = "", errored = null, id = null, needs = "", branch = null }) {
  const outcome = OUTCOMES[status] ?? null;
  // A run the owner stopped has the harness's own words for a result ("The run was stopped."): they say nothing the note
  // under the words it had streamed does not, so those words stay and the note says it (item 23 of the 2026-11-26 review).
  const stopped = status === "cancelled";
  const bare = stopped && isStoppedResult(text);
  // The goal check's note under a run's words is the run's own business (item 2130), never the answer's.
  const words = bare ? stoppedWords : answerWords(text);
  const written = words.trim() !== "";
  // A run its model service stopped says so in words of its own, not the service's line (item 1136 left its sentence,
  // a billing link and all, as the answer); the line itself stands under Details.
  const failure = status === "failed" ? runFailure(text, errored) : null;
  // A run that ended well needs no word for it, as a message that arrived needs none (item 832); a failure and a stop
  // say so.
  const label = outcome === null ? status : t(outcome.label);
  const facts = [stamp(endedAt, dateTimeFull(endedAt)), status === "done" || (stopped && written) ? null : el("span", null, label)];
  if (startedAt !== null) {
    facts.push(el("span", { class: "answer-took" }, duration(Math.max(0, endedAt - startedAt))));
  }
  const body = written && failure === null ? prose(words) : null;
  // A foot under a block (code, a table, a picture) keeps clear of it (app.css `.after-block`), said here once rather
  // than by a `:has()` over the answer's words, which cost every change of the page a style pass (item 2202).
  const afterBlock = body?.lastElementChild?.matches("pre, table, .table-scroll, .prose-code, .prose-table, figure, img, hr") === true;
  return el(
    "article",
    {
      class: `answer answer-${status}`,
      "aria-label": t("outcome.answer"),
      dataset: id === null ? null : { message: id },
    },
    el("span", { class: "turn-face" }, actorFace(actorId, faceStateAtEnd(status === "waiting" || status in UNVERIFIED_ALERTS ? "blocked" : status), null)),
    ...(failure === null
      ? [
          outcomeAlert(status, needs),
          body ?? el("div", { class: "muted" }, bare && isCutOffResult(text) ? t("outcome.cutOffEmpty") : outcome === null ? "" : t(outcome.empty)),
          stopped && written ? el("div", { class: "answer-stopped-note" }, t("outcome.stoppedNote")) : null,
        ]
      : serviceStopped(failure)),
    el(
      "div",
      { class: afterBlock ? "answer-foot after-block" : "answer-foot" },
      written ? quoteButton(words) : null,
      written ? copyButton(words, t("outcome.copy")) : null,
      written ? readAloudButton(words, readNow && status === "done") : null,
      written && branch !== null ? branchChatButton(branch) : null,
      written && reactions !== null && runId !== null ? reactions.controls(runId, "answer") : null,
      el("span", { class: "answer-facts meta-facts" }, ...facts),
      href === null ? null : el("a", { class: "small", href }, t("outcome.openTask")),
    ),
  );
}
