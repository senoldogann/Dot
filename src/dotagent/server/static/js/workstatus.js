import { icon } from "./icons.js";
// The work told in one line (item 663): with Settings › Interface › Work in a chat on "What it is doing", the steps,
// the thoughts and the commands of a run fold out of the conversation and one line under it says what the run does
// now, in a few words ("Searching the web", "Reading a page", "Thinking"). Each phrase is of what the run's latest
// event is: nothing is said that the run is not doing, and the words change only when an event changes what it does —
// never on a timer while the same work goes on. The line is a button: pressed, the conversation shows every step again,
// and pressed again folds them back. While the run works it is its words alone, with no dots and no "Show the steps"
// beside them (item 971, the owner's ask): the line itself is the way. Once the run is over and has an answer, the way to
// the steps is the answer's foot (item 842), and the line goes; over with none, the line says "Show the steps", which is
// then all it says.
//
// As a messaging app's line under the last message (item 1091, the owner's ask with screenshots of another assistant):
// a command, a file, a search or a page is said with what it is ("Running gh repo view", "Reading README.md",
// "Searching the web for “Dot”"), and while the run waits for its model the line is the model typing: three dots that
// rise in turn in the face's place, and "Typing…". The model's own thinking, when it streams one, is "Thinking…" beside
// the face, as before.
//
// While the run is at its own work, the model's few words of what it is doing (a `work_words` event, items 2555 and
// 2556, written as its step changes: "Gistsmith için kanal araştırıyor") stand in place of the step's own words, as Grok
// Bot's line says the work rather than the call at hand; a run with none says the step's words as before.
//
// The states a run is in, each from an event: waiting to start (a queued run, until `run_started`), at work (the
// words of its latest call or its model), waiting for you (an approval it asked, until it is answered),
// and stopping (Stop was pressed, until it ends). A change of state, never of words, is said to a screen reader through
// `announcer`, a polite status region: the words of each call are the line's, read when the reader comes to it.
//
// As Dot Next's `WorkLineView` (item 2662): the face of who works always stands, alive while the run moves, and the line
// is never the typing dots; a state that waits on the owner or for a stop is still — no "…" after its words and no
// shimmer, which a phone drew forever (item 1932) — while the line otherwise ends on "…"; words in sight step the line
// aside, as the phone's writing state draws none; and the step that waits on something says it on a quiet line of its own,
// "Waiting · <on what>" with the terminal's mark and Details (Dot Next's `WaitingLine`). The run's Stop stands beside either line (`stop`, item 2950). Once the run is over, the line is the fold of its work — "Worked for 2m 14s",
// which a press opens on the steps and a second folds back (`WorkFoldView`).

import { clip, el, setText } from "./dom.js";
import { t } from "./i18n.js";
import { shortTitle } from "./routinewords.js";
import { callKind, describeArguments, endWaitButton, GENERATED_PICTURE_TOOL, narrates, stepKind } from "./tools.js";

// The words for each kind of work (tools.js callKind): one phrase each, which stays while the same work goes on.
/** @type {Record<string, import("./i18n.js").WordKey>} */
const PHRASES = {
  typing: "work.typing",
  thinking: "work.thinking",
  command: "work.command",
  read: "work.read",
  write: "work.write",
  search: "work.search",
  page: "work.page",
  browser: "work.browser",
  desktop: "work.desktop",
  schedule: "work.schedule",
  memory: "work.memory",
  helper: "work.helper",
  other: "work.other",
};
// The tools whose call hands work to another run: the agent's name, when the call names one, is said.
const HANDOFF_TOOLS = new Set(["message_agent", "delegate"]);
// The calls the line says nothing of: the answer and the reaction on your message say them (item 664).
const UNSAID_TOOLS = new Set(["finish", "react"]);
// The event of a step that waits for the owner's answer, and the one that ends that wait. A question left for later
// (`question_left`) is no wait: the run goes on, and its next event says what it does.
// How much of what a call is about the line says, so that it stays one line on a phone.
const DETAIL_CHARS = 48;
// How much of the model's words the line says, as the phone's line says them (90).
const SUMMARY_CHARS = 90;
// How much of what a step waits on the waiting line says (the phone's 90).
const WAITING_CHARS = 90;
// The kinds of work said with what they are about, by the call's main argument (tools.js describeArguments): the rest
// keep their phrases, as a click's or an app's argument says nothing to the reader.
const DETAILED = {
  command: (detail) => t("work.commandOf", { what: clip(detail.split("\n")[0], DETAIL_CHARS) }),
  read: (detail) => t("work.readOf", { what: clip(lastPart(detail), DETAIL_CHARS) }),
  write: (detail) => t("work.writeOf", { what: clip(lastPart(detail), DETAIL_CHARS) }),
  search: (detail) => t("work.searchOf", { what: clip(detail, DETAIL_CHARS) }),
  page: (detail) => t("work.readOf", { what: clip(hostOf(detail), DETAIL_CHARS) }),
};

/** What a call is, in the line's words ("Running swift test", "Reading README.md", "Searching the web for “Dot”"): the
 * subtitle of a subagent's row says what it does now with them (timeline.js). */
export function callPhrase(tool, args) {
  const kind = callKind(tool);
  const about = describeArguments(args).trim();
  if (Object.hasOwn(DETAILED, kind) && about !== "") {
    return DETAILED[kind](about);
  }
  // Work handed to a helper is said with its task's short title, as the phone says it (item 2002): "Handed to a
  // helper: Check the dentist's free slots".
  if (tool === "delegate") {
    return about === "" ? t("work.helper") : t("work.helperWith", { title: shortTitle(about) });
  }
  // A tool with no phrase of its own is "Working": a tool's name is no plain word (owner 2026-11-27).
  return t(PHRASES[kind] ?? PHRASES.other);
}

/** Dot's first words in a chat (a `first_words` event, item 2018): the model's line, or the words said at once
 * when it has none ("Looking into it…"). */
export function firstWordsPhrase(text) {
  const line = text.trim();
  return line === "" ? t("work.firstWords") : line;
}

/** How long a run has worked, as the line says it beside its words ("12 s", "3 min"). */
export function workedFor(seconds) {
  const whole = Math.max(0, Math.floor(seconds));
  return whole < 60 ? t("work.forSeconds", { count: whole }) : t("work.forMinutes", { count: Math.floor(whole / 60) });
}

/** How long a stretch of work took, as a finished run's fold says it (Dot Next's `durationWords`, item 1904): "14s",
 * "2m 14s", "1h 47m 23s"; past ten hours the seconds are left out ("12h 5m"), as a day's work needs none. */
export function tookWords(seconds) {
  const whole = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(whole / 3600);
  const minutes = Math.floor((whole % 3600) / 60);
  const rest = whole % 60;
  if (hours > 0) {
    return whole < 36_000
      ? t("work.tookHoursSeconds", { hours, minutes, seconds: rest })
      : t("work.tookHours", { hours, minutes });
  }
  return minutes > 0 ? t("work.tookMinutes", { minutes, seconds: rest }) : t("work.tookSeconds", { count: rest });
}

/** What a step waits on, as the waiting line says it after its mark ("Waiting · the deploy is through"), or "" for a
 * step that waits on nothing. Dot Next's `waitingWords`: the step's own line of what it waits on, else what the call is
 * (item 1909). */
export function waitingPhrase(tool, args) {
  if (stepKind(tool) !== "wait") {
    return "";
  }
  const about = (describeArguments(args).trim().split("\n")[0] ?? "").trim();
  return t("work.waitingOn", { what: about === "" ? callPhrase(tool, args) : clip(about, WAITING_CHARS) });
}

/** What a step's message says it does next, as the line says it (item 1131): its first line, without the marks of
 * markdown or the stop at its end ("Kanıt netleşti. Son bir kontrol yapıp sonucu yazıyorum." stays whole). */
function toldWords(text) {
  const first = text.trim().split("\n")[0] ?? "";
  return first
    .replace(/[*_`#>]+/g, "")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/[.:;…]+$/u, "");
}

/** The name a path ends with ("README.md" of "~/work/README.md"). */
function lastPart(path) {
  const trimmed = path.replace(/\/+$/, "");
  return trimmed.slice(trimmed.lastIndexOf("/") + 1) || trimmed;
}

/** The site of an address ("github.com" of "https://github.com/senoldogann"), or the words as they are. */
function hostOf(address) {
  try {
    return new URL(address).host || address;
  } catch {
    return address;
  }
}

/** What a run does now, in one word (Dot's mascot follows it, item 3009): "over" once it is not at work; else a state
 * that is not its own work ("stopping", "queued", "waiting" for the owner, "away" until the owner leaves the Mac), or
 * "writing" while its words stream in sight, or the kind of its work (`PHRASES`: "typing" while it waits for its model,
 * "thinking", "command", "read", ...). Pure. */
export function lineActivity(working, state, writing, kind) {
  if (!working) {
    return "over";
  }
  if (state !== "") {
    return state;
  }
  return writing ? "writing" : kind;
}

/** Whether the chat shows the messages alone ("Messages only", item 1976, or a chat's own Show steps off): no step of
 * any kind then (item 2128). Read from the page, which holds the chat's choice while it is open. */
function messagesOnly() {
  return document.documentElement.dataset.work === "messages";
}

/**
 * The line of `rootRunId`'s work, after `face` (the still face of who works, or null). `push(record)` takes each event of
 * the chat as the timeline does, `setActive(bool)` says whether the run is at work (`queued`: it waits to start, until
 * its `run_started`), and `stopping()` that Stop was pressed. `onToggle(shown)` runs when the reader asks for
 * the steps (`shown` true) or folds them back. `announcer` is the status region that says a change of state; the page
 * places it. `startedAt` (epoch seconds) is when the run began, which the line's time counts from ("· 3 min", shown
 * with "Messages only", item 1976) until its `run_started` says. With "Messages only" a press shows no step (item 2128:
 * that choice shows none): it calls `onOpen`, which opens the chat's panel, whose Show steps shows them. `onDetails` runs
 * when the reader presses the waiting line's Details (the run's own details, as the phone's WaitingLine opens them).
 * `showTime()` says whether a finished run keeps its line, "Worked for 2m 14s" (Settings › General › Chat › Show working
 * time); without it the line is gone once the run is over, and the steps stay in the answer's foot.
 * `onActivity(activity)` is told what the run does now, in one word, each time that changes (`lineActivity`): Dot's
 * mascot follows it (item 3009); a line with no mascot leaves it out.
 */
export function createWorkStatus({ rootRunId, active, queued, onToggle, onOpen, onDetails = () => undefined, onStop = null, showTime = () => false, onActivity = /** @type {(activity: string) => void} */ (() => undefined), face, startedAt }) {
  let words = el("span", { class: "work-status-words" });
  const more = el("span", { class: "work-status-more" });
  // How long the run has worked, beside its words: run.css shows it with "Messages only" (item 1976), as a chat with a
  // person says "· 1 min" under their typing.
  const time = el("span", { class: "work-status-time" });
  let began = startedAt;
  let ticking = 0;
  // The face of who works stands first, in the place the answer's face takes (item 843), and the words where the words
  // of the messages start.
  const element = el(
    "button",
    { class: "work-status", type: "button", "aria-expanded": "false" },
    face === null ? null : el("span", { class: "turn-face", "aria-hidden": "true" }, face),
    el("span", { class: "work-hide-mark", "aria-hidden": "true" }, icon("chevronUp")),
    words,
    // A finished run's fold: a chevron that points down once its steps are open (Dot Next's WorkFoldView).
    el("span", { class: "work-fold-mark", "aria-hidden": "true" }, icon("chevron")),
    time,
    more,
  );
  const announcer = el("div", { class: "visually-hidden", role: "status" });
  // The run's Stop (item 2950, the owner's decision of 2026-12-08: the composer's send stays Send while the run works):
  // a button at the right end of the line, a sibling of it, as a button holds no button. It shows while the run works
  // and has not been stopped, also where the line itself stands aside (words streaming, an ask, "Every step"), and a
  // delegated run, whose pill has its own Stop, is given none.
  const stop = el(
    "button",
    { class: "work-stop", type: "button", title: t("composer.stopHint"), "aria-label": t("composer.stopHint"), hidden: true, onclick: () => onStop?.() },
    icon("stop"),
    el("span", null, t("composer.stop")),
  );
  // The line of a step that waits on something (item 1909, as Dot Next's WaitingLine): the terminal's mark, what it waits
  // on and Details. The work line stands aside while it shows, as the phone draws one or the other, and the run's
  // Stop (`stop`) stands beside either.
  const waitingWords = el("span", { class: "work-waiting-words" });
  // A wait_until at work ends at the owner's X (item 2754), as its row's X ends it with every step shown.
  const endWait = endWaitButton(rootRunId);
  endWait.hidden = true;
  const waitingLine = el(
    "div",
    { class: "work-waiting" },
    el("span", { class: "work-waiting-mark", "aria-hidden": "true" }, icon("terminal")),
    waitingWords,
    el("button", { class: "btn ghost sm work-waiting-details", type: "button", onclick: () => onDetails() }, t("capsule.details")),
    endWait,
  );
  let working = active;
  let waiting = queued;
  // The step that waits on something, in the waiting line's words, or "" while none does, and the step it is.
  let awaiting = "";
  let awaitingTool = "";
  // Whether the run took a step of its own, which a finished run's line is the fold of (Dot Next's WorkFold: the calls,
  // the thinking and the words on the way).
  let worked = false;
  // When the run's latest event came (epoch seconds), which a finished run's fold ends at.
  let endedAt = 0;
  let kind = "typing";
  let name = "";
  // What the call at work is about, in the line's words, or "" (DETAILED).
  let detail = "";
  // The calls of the run that have not come back: a step's read-only calls run at once, and the model is asked again
  // only when the last of them is back.
  let open = 0;
  // An approval or a question of the run waits for the reader: its card says what, the line that the run waits.
  let asking = false;
  // A desktop step waits for the owner to step away from the Mac (item 2222), until its `desktop_away`.
  let away = false;
  // The step writes its message: the message itself says what goes on, and the line steps aside.
  let writing = false;
  let halting = false;
  let shown = false;
  // What the run's latest message said it does next (item 1131), "" once a step says nothing: the line says it while
  // the step's calls run and the model is asked again, as the message folded with the steps.
  let told = "";
  // The main model's few words of what the run is doing (a `work_words` event), "" until it has written some.
  let summary = "";
  // The state last said to a screen reader, so that each is said once.
  let said = "";
  // What the run does now, in the one word last told to `onActivity`.
  let toldActivity = "";

  /** The state the run is in, of those a reader is told of: "" while it is at work, whose words are the line's. */
  function state() {
    if (!working) {
      return "";
    }
    if (halting) {
      return "stopping";
    }
    if (waiting) {
      return "queued";
    }
    if (asking) {
      return "waiting";
    }
    // A desktop step waits for the owner to step away from the Mac (item 2222): a state of its own, said to a screen
    // reader as the others are, and kept while words are written, as on the phone.
    return away ? "away" : "";
  }

  function phrase() {
    const now = state();
    if (now === "stopping") {
      return t("work.stopping");
    }
    if (now === "queued") {
      return t("work.queued");
    }
    if (now === "waiting") {
      return t("work.waitingForYou");
    }
    if (now === "away") {
      return t("work.awayWaiting");
    }
    // At its own work, the model's words say what the run is doing (item 2556), whichever call is at hand.
    if (summary !== "") {
      return clip(summary, SUMMARY_CHARS);
    }
    // "Messages only" draws those words as the message right above the line, which then says the call at hand rather
    // than the same sentence again (item 2472, Grok Bot's line under its message).
    if (told !== "" && !messagesOnly()) {
      return told;
    }
    if (detail !== "") {
      return detail;
    }
    if (kind === "helper" && name !== "") {
      return t("work.waitingFor", { name });
    }
    return t(PHRASES[kind] ?? PHRASES.other);
  }

  function paintTime() {
    setText(time, working ? `· ${workedFor(Date.now() / 1000 - began)}` : "");
  }

  /** Whether the line moves (Dot Next's `workLineMoves`): it shimmers, and ends its words on "…", only while the run
   * works on its own; a state that waits on the owner or for a stop is still, which may last hours with the chat on
   * screen (item 1932). */
  function moves(now) {
    return working && now !== "waiting" && now !== "away" && now !== "stopping";
  }

  /** The waiting line shows while the run waits on something and nothing else has the reader's eye: not with Stop
   * pressed, and not with an ask of theirs, which is the dock's. */
  function waitsNow() {
    return awaiting !== "" && working && !halting && !asking;
  }

  /** The waiting line as it stands: its words, and whether it shows at all. Written only on a change, as the run's
   * events come several to a second. */
  function paintWaiting() {
    const shows = waitsNow();
    if (shows) {
      setText(waitingWords, awaiting);
    }
    const ends = shows && awaitingTool === "wait_until";
    if (endWait.hidden === ends) {
      endWait.hidden = !ends;
    }
    if (waitingLine.hasAttribute("data-shown") !== shows) {
      waitingLine.toggleAttribute("data-shown", shows);
    }
    if (element.hasAttribute("data-waiting") !== shows) {
      element.toggleAttribute("data-waiting", shows);
    }
  }

  /** The time ticks each second while the run works and the line is on the page; it stops once either ends. */
  function tick() {
    window.clearInterval(ticking);
    ticking = 0;
    paintTime();
    if (working) {
      ticking = window.setInterval(() => {
        if (!working || (element.dataset.placed === "true" && !element.isConnected)) {
          window.clearInterval(ticking);
          ticking = 0;
          return;
        }
        if (element.isConnected) {
          element.dataset.placed = "true";
        }
        paintTime();
      }, 1000);
    }
  }

  function announce() {
    // A run that is over leaves what was said last: the page says its end there (the answer's), which a repaint of
    // the line must not wipe.
    if (!working) {
      said = "";
      return;
    }
    const now = state();
    if (now === said) {
      return;
    }
    said = now;
    announcer.textContent = now === "" ? "" : phrase();
  }

  /** An attribute of the line written only when it changes: the line is painted at every event of a streaming run, and
   * the browser styles the page again for each write, the same value or not. */
  function put(attribute, value) {
    if (element.getAttribute(attribute) !== value) {
      element.setAttribute(attribute, value);
    }
  }

  /** Whether the steps the line opened draw what the run does now themselves (item 2240): its thinking as it is written,
   * its call at work, what its message said it does next, a step that waits for the owner to leave the Mac. The line
   * then says none of it again (two "Thinking" lines, one under the other) and is only the way to fold them back; a run
   * that waits to start, for its model, for the reader or for its stop has no step of its own, and the line says that. */
  function stepsDrawTheWork(now) {
    if (!shown || !working || messagesOnly()) {
      return false;
    }
    return now === "away" || (now === "" && (told !== "" || kind !== "typing"));
  }

  function paint() {
    const now = state();
    const folds = stepsDrawTheWork(now);
    // A run that took a step of its own, over, keeps its line as the fold of that work: how long it took, which a press
    // opens on the steps (Dot Next's WorkFoldView, item 1904). One that took none leaves no line once it is over.
    // A finished run's line is its working time, "Worked for 2m 14s": shown only where Settings › General › Chat says so.
    const fold = !working && worked && showTime();
    put("data-state", working ? (writing && now === "" ? "quiet" : "working") : "over");
    // Written only on a change, as the line is painted at every event of a streaming run.
    const stoppable = working && !halting && onStop !== null;
    if (stop.hidden === stoppable) {
      stop.hidden = !stoppable;
    }
    put("data-stoppable", onStop === null ? "false" : "true");
    put("data-kind", folds ? "steps" : now === "" ? kind : now);
    // A still state says its words once, with no "…" after them (Dot Next's workLineMoves).
    put("data-move", moves(now) ? "" : "none");
    put("data-fold", fold ? "" : "none");
    const line = folds
      ? t("work.hideSteps")
      : working
        ? `${phrase()}${moves(now) ? "…" : ""}`
        : fold
          ? t("timeline.workedFor", { took: tookWords(endedAt - began) })
          : "";
    if (line !== words.textContent) {
      // A new span, so that the new words fade in as the first ones did.
      const fresh = el("span", { class: "work-status-words" }, line);
      words.replaceWith(fresh);
      words = fresh;
    }
    // Shown only once the run is over: while it works the line itself shows and folds the steps, and the words stay
    // in its name for a screen reader, out of sight (item 977), as its tooltip says them to the pointer. A finished
    // run's fold is its words alone: a second way to the same steps would be one too many.
    const toggleWords = messagesOnly() ? t("work.openPanel") : shown ? t("work.hideSteps") : t("work.showSteps");
    // Out of sight while it works, the words stay in its name for a screen reader (item 977); a fold has none.
    setText(more, fold ? "" : toggleWords);
    more.classList.toggle("visually-hidden", working || fold);
    if (messagesOnly()) {
      element.removeAttribute("aria-expanded");
    } else {
      put("aria-expanded", String(shown));
    }
    put("title", toggleWords);
    paintWaiting();
    announce();
    const activity = lineActivity(working, now, writing, kind);
    if (activity !== toldActivity) {
      toldActivity = activity;
      onActivity(activity);
    }
  }

  function become(next, agent, about) {
    kind = next;
    name = agent;
    detail = about;
    asking = false;
    writing = false;
    paint();
  }

  function toggle() {
    if (messagesOnly()) {
      onOpen();
      return;
    }
    shown = !shown;
    paint();
    onToggle(shown);
  }

  element.addEventListener("click", toggle);

  function push(record) {
    if (record.run_id !== rootRunId) {
      return;
    }
    const data = record.data ?? {};
    // When the latest event came: a finished run's fold ends there, as the phone's fold ends at its last row.
    if (typeof record.ts === "number" && record.ts > endedAt) {
      endedAt = record.ts;
    }
    if (record.kind === "run_started") {
      waiting = false;
      began = record.ts;
      paintTime();
      paint();
      return;
    }
    if (record.kind === "tool_call") {
      open += 1;
    } else if (record.kind === "tool_result") {
      open = Math.max(0, open - 1);
      // The step that waited on something came back: the waiting line goes and the line says the work again.
      if (awaiting !== "" && data.tool === awaitingTool) {
        awaiting = "";
        awaitingTool = "";
        paint();
      }
    }
    // The model is asked again once the last of the step's calls came back, and `model_call` is told when an answer
    // came: in between the run waits for the model, which is it typing. Only a call of the run's own steps says so: a
    // side call of the run (the model's words of item 2555, which come at every change of step) leaves a call at
    // work and a wait for the owner as they are.
    if (record.kind === "assistant") {
      const text = typeof data.text === "string" ? data.text : "";
      told = text.trim() !== "" && narrates(Array.isArray(data.tool_calls) ? data.tool_calls : []) ? toldWords(text) : "";
      asking = false;
      writing = false;
      paint();
    } else if ((record.kind === "model_call" && data.purpose === "step") || (record.kind === "tool_result" && open === 0)) {
      become("typing", "", "");
    } else if (record.kind === "delta" && data.kind === "thinking") {
      worked = true;
      become("thinking", "", "");
    } else if (record.kind === "delta" && data.kind !== "reset" && data.says !== "update" && String(data.text ?? "").trim() !== "") {
      // Words in sight step the line aside, as they say what goes on: a message's, and those that may be the answer
      // (item 1166). An update streams folded with the steps, and the line says the work while it does.
      writing = true;
      paint();
    } else if (record.kind === "tool_call" && typeof data.tool === "string" && !UNSAID_TOOLS.has(data.tool)) {
      const agent = typeof data.args?.agent === "string" ? data.args.agent : "";
      worked = true;
      // A step that waits on something is the waiting line's (item 1909): its own result ends the wait.
      awaiting = waitingPhrase(data.tool, data.args);
      awaitingTool = awaiting === "" ? "" : data.tool;
      if (HANDOFF_TOOLS.has(data.tool)) {
        become("helper", agent, "");
        return;
      }
      // A picture made is drawing (item 3009: the mascot's status word). `PHRASES` has no `draw` on purpose: the line
      // says it as any other call, through `PHRASES.other`.
      const next = data.tool === GENERATED_PICTURE_TOOL ? "draw" : callKind(data.tool);
      const about = describeArguments(data.args).trim();
      become(next, "", Object.hasOwn(DETAILED, next) && about !== "" ? DETAILED[next](about) : "");
    } else if (record.kind === "work_words") {
      summary = typeof data.text === "string" ? data.text.trim() : "";
      paint();
    } else if (record.kind === "desktop_waiting_away") {
      // A desktop step waits for the owner to step away from the Mac (item 1890): the line says so, not "Working on the
      // Mac", which read as a step that hung (item 2222). `desktop_away` ends the wait, and the line says the work again
      // in the words it had, as the phone's does.
      away = true;
      paint();
    } else if (record.kind === "desktop_away") {
      away = false;
      paint();
    } else if (record.kind === "approval_requested") {
      asking = true;
      writing = false;
      paint();
    } else if (record.kind === "approval_decided") {
      // Answered: the step goes on (or is refused), and the line says the work it was at again.
      asking = false;
      paint();
    }
  }

  function setActive(value) {
    if (value !== working) {
      working = value;
      // A new run starts with no work behind it; the work of the run that ended stands, which its line is the fold of.
      if (value) {
        worked = false;
        endedAt = 0;
      }
      awaiting = "";
      awaitingTool = "";
      told = "";
      summary = "";
      kind = "typing";
      name = "";
      detail = "";
      open = 0;
      asking = false;
      away = false;
      writing = false;
      halting = false;
      waiting = false;
      paint();
      tick();
    }
  }

  paint();
  tick();
  return {
    element,
    waiting: waitingLine,
    stop,
    announcer,
    push,
    setActive,
    stopping: () => {
      halting = true;
      paint();
    },
    // The steps shown or folded back from elsewhere: the answer's foot (item 842), which starts from whether they are.
    toggle,
    shown: () => shown,
  };
}
