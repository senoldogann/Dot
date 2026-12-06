// The commands at work in a chat (item 229): right above the composer, a row
// for each terminal session of the chat whose program runs, with its command, how long it has run and a Stop. The dot
// of a command in the background pulses: when it ends, its chat is told, by a note to the run at work there or, with
// none, in a run Dot starts (item 437). The daemon keeps the sessions, so every open page shows them as they open and
// end; a list the page could not read says so, with Read again.

import { api } from "./api.js";
import { clip, duration, el, setText } from "./dom.js";
import { onLifecycle, onLiveRead } from "./state.js";
import { attempt, confirmDialog } from "./ui.js";
import { t } from "./i18n.js";

const TERMINALS_CHANGED = "terminals_changed";
const COMMAND_CHARS = 120;
const TICK_MS = 1000;

/** How long the program of `session` has run at `now` (seconds). */
function took(session, now) {
  return duration(Math.max(now - session.started_at, 0));
}

/**
 * The line of the commands at work in the chat `threadId`, which goes right above the composer. Returns `{ element,
 * dispose() }`. `onChange({ count, problem })` hears of every read: how many commands are at work, and whether they
 * could not be read; the phone's capsule says it (item 1383).
 */
export function backgroundWork({ threadId, onChange }) {
  const list = el("ul", { class: "background-list" });
  const problem = el("span", null);
  const unread = el(
    "div",
    { class: "background-unread", hidden: true },
    problem,
    el("button", { class: "btn sm ghost", type: "button", onclick: () => load() }, t("background.readAgain")),
  );
  const element = el(
    "section",
    { class: "background-work", role: "region", "aria-label": t("background.commandsAtWork"), "aria-live": "polite", hidden: true },
    unread,
    list,
  );
  // The time of each row, to count on.
  let shown = [];
  let ticker = null;

  function row(session, now) {
    const command = clip(session.command, COMMAND_CHARS);
    const time = el("span", { class: "background-time" }, took(session, now));
    const stop = el(
      "button",
      { class: "btn ghost sm", type: "button", "aria-label": t("background.stopCommand", { command }), onclick: () => stopSession(session) },
      t("background.stop"),
    );
    shown.push({ session, time });
    return el(
      "li",
      { class: "background-row", "data-wakes": String(session.background), title: session.command },
      el("span", { class: "status-dot", "aria-hidden": "true" }),
      el(
        "span",
        { class: "background-label" },
        el("span", { class: "background-word" }, t("background.running")),
        el("span", { class: "background-command" }, command),
        session.background ? el("span", { class: "visually-hidden" }, t("background.dotIsToldWhenIt")) : null,
      ),
      time,
      stop,
    );
  }

  function tick() {
    const now = Date.now() / 1000;
    for (const { session, time } of shown) {
      setText(time, took(session, now));
    }
  }

  function paint(sessions) {
    const now = Date.now() / 1000;
    shown = [];
    list.replaceChildren(...sessions.map((session) => row(session, now)));
    element.hidden = sessions.length === 0 && unread.hidden;
    onChange({ count: sessions.length, problem: false });
    if (shown.length > 0 && ticker === null) {
      ticker = setInterval(tick, TICK_MS);
    } else if (shown.length === 0 && ticker !== null) {
      clearInterval(ticker);
      ticker = null;
    }
  }

  // The newest read paints: the first live's read may answer before the one the page took as it opened.
  let reads = 0;

  async function load() {
    const mine = ++reads;
    try {
      const sessions = await api.get(`/threads/${encodeURIComponent(threadId)}/terminals`);
      if (mine !== reads) {
        return;
      }
      unread.hidden = true;
      paint(sessions.filter((session) => !session.ended));
    } catch (error) {
      if (mine !== reads) {
        return;
      }
      problem.textContent = t("background.theCommandsAtWorkCould", { message: error.message });
      unread.hidden = false;
      element.hidden = false;
      onChange({ count: shown.length, problem: true });
    }
  }

  async function stopSession(session) {
    const confirmed = await confirmDialog({
      title: t("background.stopThisCommand"),
      message: t("background.itEndsWithEverythingIt", { clip: clip(session.command, COMMAND_CHARS) }),
      confirmLabel: t("background.stop"),
      danger: true,
      focusCancel: true,
    });
    if (!confirmed) {
      return;
    }
    await attempt(async () => {
      await api.del(`/threads/${encodeURIComponent(threadId)}/terminals/${encodeURIComponent(session.id)}`);
      await load();
    });
  }

  const stopLifecycle = onLifecycle((event) => {
    if (event.kind === TERMINALS_CHANGED && event.data.thread_id === threadId) {
      load();
    }
  });
  // A command started before this page followed the stream sent no event this page saw: the list is read again each
  // time the stream is live.
  const stopLive = onLiveRead(load);

  load();
  return {
    element,
    dispose: () => {
      stopLifecycle();
      stopLive();
      if (ticker !== null) {
        clearInterval(ticker);
        ticker = null;
      }
    },
  };
}
