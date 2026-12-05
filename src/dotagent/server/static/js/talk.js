// Talk to Dot (item 2652): a conversation by voice in the chat, through Cadence's Gemini Live. The composer's Talk button
// starts it: the page asks the daemon whether Talk can start (the owner's switch, Cadence on this Mac, the Google key),
// loads Cadence's own page client (`/voice/static/cadence-voice.js`), and opens `/api/voice/live`, whose first message is
// a one-use ticket the daemon hands out for this chat (never in the address). What needs work becomes a run of the chat
// on the daemon; the voice says its steps and its answer, and the chat shows the run as for a typed message. While Talk
// is on, the panel over the box shows that the microphone is on, what Dot heard and what it says, and its End button.
// A line that says why Talk cannot start, or why it ended, is shown and said with a voice of this Mac (readaloud.js):
// nothing starts in its place.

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
  let voice = null;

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

  function stop() {
    const ending = voice;
    voice = null;
    ending?.stop();
    paint(false);
  }

  async function start() {
    let ready;
    try {
      ready = await api.get("/voice/talk");
    } catch (error) {
      tell(refusalText(error));
      return;
    }
    if (ready.refusal !== null) {
      tell(t(REFUSALS[ready.refusal]));
      return;
    }
    let client;
    try {
      client = await loadClient();
    } catch (error) {
      tell(error.message);
      return;
    }
    const session = client({
      url: socketUrl(),
      firstMessage: async () => (await api.post("/voice/sessions", { thread_id: threadId })).ticket,
      onState: (name) => {
        if (name === "ended") {
          // The daemon ended the session and said why in its last line (a refusal of Google's, a long silence).
          const why = said.textContent;
          stop();
          tell(why || t("talk.closed"));
          return;
        }
        setText(state, STATES[name] === undefined ? "" : t(STATES[name]));
      },
      onCaption: (who, text) => setText(who === "user" ? heard : said, text),
      onClose: () => {
        if (voice === session) {
          stop();
          tell(t("talk.closed"));
        }
      },
    });
    voice = session;
    paint(true);
    try {
      await session.start();
    } catch (error) {
      if (voice === session) {
        stop();
        tell(refusalText(error));
      }
    }
  }

  button.addEventListener("click", () => (voice === null ? start() : stop()));
  end.addEventListener("click", stop);
  return { button, panel, dispose: stop };
}
