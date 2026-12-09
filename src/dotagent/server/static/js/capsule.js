// The line over the composer (items 297, 352 and 360): that the run waits for you, waits to start, waits on its helpers
// or stops (a run that simply works says nothing here, item 2105: the conversation's work line says it); how far its plan
// has come (item 644: a tap opens the plan over the composer); how its helpers stand; how many messages wait
// in the queue. Each part is the way to where it is told of. It says neither what the run does now, which the
// conversation shows, nor how many commands run in the chat, which stand right under it (item 360). The line shows on
// every width while one of its parts has something to say, and goes once none has; a part comes and goes as what it
// tells does. The run is stopped from the composer's send, a Stop while the box is empty (item 120, back with item 2982); once it is
// pressed the line says it stops until the run ends.

import { el, setText } from "./dom.js";
import { t, tCount } from "./i18n.js";
import { icon } from "./icons.js";
import { flockState } from "./timeline.js";
import { waitCounts } from "./waitcounts.js";

/**
 * The line. A tap on a part calls `onWork()`, `onHelpers()` (null: the helpers' part is no button) or `onQueued()`; the
 * plan's part is `plan`,
 * whose popover (planbubble.js) opens on its click. Returns `element`, `plan`, `stopping()` (Stop was pressed: the line
 * says the run stops until it no longer works) and `paint({ status, plan, helpers, queued })`:
 * the run's status, how many of its plan's steps are done of how many
 * (`{ done, total }`, or null), the statuses of its helpers, the statuses of those it stopped waiting for (`released`),
 * whether it has stopped and only waits for its helpers (`waits`), the messages queued and whether the page has lost
 * the run's stream for long enough to say so (`reconnecting`).
 * `status` is null for a run that no longer works.
 */
export function createCapsule({ onWork, onHelpers, onQueued }) {
  const workMark = el("span", { class: "capsule-mark" });
  const workText = el("span", { class: "capsule-time" });
  const work = el("button", { class: "capsule-part capsule-work", type: "button", onclick: onWork }, workMark, workText);
  const planText = el("span");
  const plan = el("button", { class: "capsule-part capsule-plan", type: "button", hidden: true }, icon("squareCheck"), planText);
  const helpersText = el("span");
  // With no `onHelpers` (developer mode off, item 3020: the Lineage it opened is not shown) the part only tells.
  const helpers =
    onHelpers === null
      ? el("span", { class: "capsule-part capsule-helpers" }, icon("users"), helpersText)
      : el("button", { class: "capsule-part capsule-helpers", type: "button", onclick: onHelpers }, icon("users"), helpersText);
  const queuedText = el("span");
  const queued = el("button", { class: "capsule-part capsule-queued", type: "button", onclick: onQueued }, icon("listOrdered"), queuedText);
  // A group, not a live region: its time changes every second, which a screen reader would read out each time.
  const element = el("div", { class: "capsule", role: "group", "aria-label": t("capsule.label"), hidden: true }, work, plan, helpers, queued);
  let markFor = null;
  // Stop was pressed and the run has not ended yet.
  let halting = false;

  function paint({ status, plan: steps = null, helpers: statuses, released = [], team = false, waits, queued: waiting, reconnecting }) {
    const working = status !== null;
    if (!working) {
      halting = false;
    }
    const total = steps?.total ?? 0;
    plan.hidden = !working || total === 0;
    setText(planText, total === 0 ? "" : t("capsule.plan", { done: steps.done, total }));
    plan.setAttribute("aria-label", total === 0 ? t("capsule.planLabel") : t("capsule.planDone", { done: steps.done, total }));
    const blocked = status === "blocked";
    const { letGo, waitedFor } = waitCounts(statuses, released);
    // "Waiting for N helpers" only while the run has stopped for them (`waits`, waitsOnHelpers in waitcounts.js); while it
    // works beside them it says Working, and its helpers keep their own part (the owner's report of 2026-11-27).
    const waitsNow = waits && waitedFor > 0 && status === "running";
    // A run that simply works has no part here (item 2105). A lasting loss of the run's stream is said here, on every
    // width, as DotNext's capsule says it (item 2024): no note over the conversation.
    work.hidden = !reconnecting && (!working || !(halting || blocked || status === "queued" || waitsNow));
    work.dataset.state = reconnecting ? "unreached" : blocked ? "waiting" : "working";
    // No spinner: the words and the ticking time say the run works; only a wait for the owner wears a mark (a bell).
    if (!work.hidden && markFor !== work.dataset.state) {
      markFor = work.dataset.state;
      workMark.replaceChildren(...(blocked ? [icon("bell")] : []));
    }
    setText(
      workText,
      halting
        ? t("capsule.stopping")
        : reconnecting
          ? t("dock.reconnecting")
          : blocked
          ? t("work.waitingForYou")
          : status === "queued"
            ? t("work.queued")
            : waitsNow
              ? tCount(waitedFor, "capsule.waitOne", "capsule.waitMany")
              : "",
    );
    // How the helpers stand, and whether the run waits on them or they work on in the background, in the helpers' part's
    // name (item 2251): the line that said it over the composer, with the first helper's goal, Details and a second Stop,
    // is gone (the owner, 2026-11-30: "it looks ugly"); the part opens the Lineage, the composer's send is the Stop.
    const told = waitsNow ? tCount(waitedFor, "capsule.waitOne", "capsule.waitMany") : letGo > 0 ? (team ? tCount(letGo, "capsule.membersOne", "capsule.membersMany") : tCount(letGo, "capsule.backgroundOne", "capsule.backgroundMany")) : "";
    const flock = flockState(statuses);
    helpers.setAttribute("aria-label", told === "" ? flock : `${flock}. ${told}`);
    helpers.title = told;
    // Members let go work on after the lead's run ended (item 2896): their part stays while any of them does.
    helpers.hidden = (!working && letGo === 0) || statuses.length === 0;
    setText(helpersText, flock);
    queued.hidden = waiting === 0;
    setText(queuedText, waiting === 0 ? "" : t("capsule.queued", { count: waiting }));
    element.hidden = work.hidden && plan.hidden && helpers.hidden && queued.hidden;
  }

  return {
    element,
    plan,
    paint,
    stopping: () => {
      halting = true;
      setText(workText, t("capsule.stopping"));
      work.hidden = false;
      element.hidden = false;
    },
  };
}
