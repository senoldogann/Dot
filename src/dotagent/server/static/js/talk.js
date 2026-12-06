// Talk to Dot (item 2652): a conversation by voice in the chat, through Cadence's Gemini Live. The composer's Talk button
// starts it: the page asks the daemon whether Talk can start (the owner's switch, Cadence on this Mac, the Google key),
// loads Cadence's own page client (`/voice/static/cadence-voice.js`), and opens `/api/voice/live`, whose first message is
// a one-use ticket the daemon hands out for this chat (never in the address). What needs work becomes a run of the chat
// on the daemon; the voice says its steps and its answer, and the chat shows the run as for a typed message. While Talk
// is on, the panel over the box shows that the microphone is on, what Dot heard and what it says, and its End button.
// A line that says why Talk cannot start, or why it ended, is shown and said with a voice of this Mac (readaloud.js):
// nothing starts in its place.
//
// The page's sound (item 2704): Cadence's client makes its AudioContext when `start()` runs, and a browser that lets an
// AudioContext run only when it was made or resumed in a click (Safari, and the web views built on its engine) kept it
// suspended when the page had waited for the daemon first: the microphone's worklet never ran, nothing was sent, and
// nothing came back. So the context is made here, inside the click, and handed to the client when it asks for its own;
// the page checks that it runs, and tells the daemon what it saw (`POST /api/voice/report`), which logs it beside its
// own count of the session's frames.

import { ApiError, api } from "./api.js";
import { el, setText } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { voiceLanguage } from "./readaloud.js";
import { toast } from "./ui.js";
import { canSpeak, readAloud } from "./voice.js";

const CLIENT = "/voice/static/cadence-voice.js";
// The words of each reason the daemon gives for refusing a session (`TalkError`'s `context.code`).
const REFUSALS = {
  off: "talk.off",
  unavailable: "talk.unavailable",
  missing_key: "talk.missingKey",
  unsafe_environment: "talk.unsafe",
  talking: "talk.talking",
};
const STATES = { listening: "talk.listening", thinking: "talk.thinking", speaking: "talk.speaking" };

/**
 * @typedef {{ start(): Promise<void>, stop(): void }} CadenceSession
 * @typedef {(options: object) => CadenceSession} CadenceClient
 */

/** @type {Promise<CadenceClient> | null} */
let loading = null;

/** The client Cadence's script defined on the window, if it is loaded. */
function loadedClient() {
  const scope = /** @type {{ CadenceVoice?: CadenceClient }} */ (/** @type {unknown} */ (window));
  return scope.CadenceVoice;
}

/** Cadence's page client, loaded once: it defines `CadenceVoice` on the window. */
function loadClient() {
  const loaded = loadedClient();
  if (loaded !== undefined) {
    return Promise.resolve(loaded);
  }
  loading ??= new Promise((resolve, reject) => {
    const script = el("script", { src: CLIENT });
    script.addEventListener("load", () => {
      const client = loadedClient();
      if (client === undefined) {
        loading = null;
        reject(new Error(t("talk.noClient")));
        return;
      }
      resolve(client);
    });
    script.addEventListener("error", () => {
      loading = null;
      reject(new Error(t("talk.noClient")));
    });
    document.head.append(script);
  });
  return loading;
}

/**
 * An AudioContext made now. Called first in the click's own turn: a context made or resumed there is allowed to run, one
 * made after an await is not, in a browser that asks for a gesture. Null when the browser has none.
 */
function unlockedContext() {
  const scope = /** @type {{ AudioContext?: typeof AudioContext, webkitAudioContext?: typeof AudioContext }} */ (
    /** @type {unknown} */ (window)
  );
  const Context = scope.AudioContext ?? scope.webkitAudioContext;
  if (Context === undefined) {
    return null;
  }
  try {
    const context = new Context({ latencyHint: "interactive" });
    context.resume().catch(() => undefined);
    return context;
  } catch {
    return null;
  }
}

/**
 * Start `session` with `context` as the AudioContext its client makes: the client builds its own while `start()` runs, in
 * that call's first turn, so the constructor answers with this one for that call alone.
 */
function startWith(session, context) {
  if (context === null) {
    return session.start();
  }
  const scope = /** @type {{ AudioContext: unknown }} */ (/** @type {unknown} */ (window));
  const own = scope.AudioContext;
  scope.AudioContext = function handed() {
    return context;
  };
  try {
    return session.start();
  } finally {
    scope.AudioContext = own;
  }
}

/**
 * Keep the stream the client's `getUserMedia` call gets, in `held.stream`, until the returned function puts the call back:
 * the page reports the state of its track, which says whether the system gives it any sound.
 */
function holdMicrophone(held) {
  const devices = navigator.mediaDevices;
  const own = devices.getUserMedia;
  devices.getUserMedia = async function getUserMedia(...asked) {
    const stream = await own.apply(devices, asked);
    held.stream = stream;
    return stream;
  };
  return () => {
    devices.getUserMedia = own;
  };
}

/** The state of the microphone's track, in the words the daemon's report knows. */
function microphoneState(stream) {
  const track = stream?.getAudioTracks()[0];
  if (track === undefined) {
    return "none";
  }
  return track.readyState === "ended" ? "ended" : track.muted ? "muted" : "live";
}

/** Whether `context` runs, after asking it to: `resume()` settles at once where the browser allows it. */
async function runs(context) {
  if (context === null || context.state === "running") {
    return true;
  }
  await Promise.race([context.resume().catch(() => undefined), new Promise((resolve) => setTimeout(resolve, 1500))]);
  return context.state === "running";
}

/** The address of the session's socket, on this page's own origin (the guard answers no other). */
function socketUrl() {
  const url = new URL("/api/voice/live", window.location.href);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return url.href;
}

/** Show `text` and say it with a voice of this Mac. */
function tell(text) {
  toast("error", text);
  if (canSpeak()) {
    readAloud(text, voiceLanguage(), () => undefined, () => undefined);
  }
}

/** The words of why a session could not start. */
function refusalText(error) {
  const code = error instanceof ApiError ? error.context?.code : undefined;
  return code in REFUSALS ? t(REFUSALS[code]) : t("talk.failed", { problem: error.message });
}

/**
 * The Talk button and its panel for the chat `threadId`; null for a box with no chat, or a browser that cannot record
 * the way Cadence does (no AudioWorklet, no microphone).
 */
export function createTalk(threadId) {
  if (threadId === null || !("AudioWorkletNode" in window) || !navigator.mediaDevices?.getUserMedia) {
    return null;
  }
  const state = el("span", { class: "talk-state", role: "status" });
  const heard = el("p", { class: "talk-line talk-heard" });
  const said = el("p", { class: "talk-line talk-said" });
  const end = el("button", { class: "btn ghost sm talk-end", type: "button" }, t("talk.end"));
  const panel = el(
    "div",
    { class: "talk-panel", hidden: true, role: "region", "aria-label": t("talk.title") },
    el(
      "div",
      { class: "talk-head" },
      el("span", { class: "talk-live", "aria-hidden": "true" }),
      el("span", { class: "talk-mic" }, t("talk.micOn")),
      state,
      end,
    ),
    heard,
    said,
  );
  const button = el(
    "button",
    { class: "btn ghost sm talk-button", type: "button", title: t("talk.start"), "aria-label": t("talk.start"), "aria-pressed": "false" },
    icon("volume"),
  );
  /** The session the panel shows, once a start made one. @type {CadenceSession | null} */
  let voice = null;
  /** The start in flight: the panel holds one at a time, so a second press begins nothing. @type {Promise<void> | null} */
  let pending = null;
  /** The start the panel is on: disposing the panel makes every start still in flight stale, and it makes no session. */
  let wanted = 0;

  function paint(on) {
    panel.hidden = !on;
    button.setAttribute("aria-pressed", String(on));
    button.classList.toggle("talking", on);
    if (!on) {
      setText(state, "");
      setText(heard, "");
      setText(said, "");
    }
  }

  // The page's sound in this session: its AudioContext, and the loudest the voice has been played.
  let context = null;
  let loudest = 0;
  const held = { stream: null };

  /** Tell the daemon what the page saw of its own audio; it logs it, and a failure to tell is of no matter. */
  function report(phase, why) {
    api
      .post("/voice/report", {
        phase,
        audio_context: context?.state ?? "none",
        sample_rate: Math.round(context?.sampleRate ?? 0),
        microphone: microphoneState(held.stream),
        played: loudest > 0.001,
        level: Math.min(1, loudest),
        why,
      })
      .catch(() => undefined);
  }

  function stop(why = "stopped") {
    const ending = voice;
    voice = null;
    if (ending !== null) {
      report("ended", why);
    }
    ending?.stop();
    paint(false);
  }

  function release() {
    context?.close().catch(() => undefined);
    context = null;
  }

  /**
   * A start the panel asked for: the readiness check, Cadence's client, then the session. One that outlived its panel
   * (its chat closed, another chat opened) stops at its next await and makes no session (item 2735).
   * @param {number} mine
   */
  async function begin(mine) {
    const wantedNow = () => wanted === mine;
    /** A start the panel no longer wants lets go of its sound and ends there. */
    const stale = () => {
      if (wantedNow()) {
        return false;
      }
      release();
      return true;
    };
    let ready;
    try {
      ready = await api.get("/voice/talk");
    } catch (error) {
      release();
      if (wantedNow()) {
        tell(refusalText(error));
      }
      return;
    }
    if (stale()) {
      return;
    }
    if (ready.refusal !== null) {
      release();
      tell(t(REFUSALS[ready.refusal]));
      return;
    }
    let client;
    try {
      client = await loadClient();
    } catch (error) {
      release();
      if (wantedNow()) {
        tell(error.message);
      }
      return;
    }
    if (stale()) {
      return;
    }
    const session = client({
      url: socketUrl(),
      firstMessage: async () => (await api.post("/voice/sessions", { thread_id: threadId })).ticket,
      onState: (name) => {
        if (voice !== session) {
          return;
        }
        if (name === "ended") {
          // The daemon ended the session and said why in its last line (a refusal of Google's, a long silence).
          const why = said.textContent;
          stop("ended");
          tell(why || t("talk.closed"));
          return;
        }
        setText(state, STATES[name] === undefined ? "" : t(STATES[name]));
      },
      onCaption: (who, text) => {
        if (voice === session) {
          setText(who === "user" ? heard : said, text);
        }
      },
      onLevel: (level) => {
        loudest = Math.max(loudest, level);
      },
      onClose: () => {
        if (voice === session) {
          stop("closed");
          tell(t("talk.closed"));
        }
      },
    });
    if (!wantedNow()) {
      session.stop();
      release();
      return;
    }
    voice = session;
    paint(true);
    const letGo = holdMicrophone(held);
    try {
      await startWith(session, context);
    } catch (error) {
      if (voice === session) {
        stop("failed");
        tell(refusalText(error));
      }
      return;
    } finally {
      letGo();
    }
    if (voice !== session) {
      return;
    }
    // The microphone is live and the socket is open. A context the browser keeps suspended plays nothing and hears
    // nothing: say so now, not after a minute of a panel that says "Listening".
    const running = await runs(context);
    if (voice !== session) {
      return;
    }
    if (!running) {
      report("started", "failed");
      stop("failed");
      tell(t("talk.noSound"));
      return;
    }
    context?.addEventListener("statechange", () => {
      if (voice === session && context?.state === "suspended") {
        context.resume().catch(() => undefined);
      }
    });
    report("started", "");
  }

  /** Start one session, or do nothing while one is starting or at work: never two starts at once. */
  async function start() {
    if (pending !== null || voice !== null) {
      return;
    }
    // First, inside the click: a context made after the awaits below would stay suspended in Safari.
    context = unlockedContext();
    loudest = 0;
    held.stream = null;
    const attempt = begin(++wanted);
    pending = attempt;
    try {
      await attempt;
    } finally {
      if (pending === attempt) {
        pending = null;
      }
    }
  }

  button.addEventListener("click", () => (voice === null ? start() : stop()));
  end.addEventListener("click", () => stop());
  return {
    button,
    panel,
    dispose: () => {
      wanted += 1;
      stop();
    },
  };
}
