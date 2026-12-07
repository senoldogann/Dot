// Talk to Dot (item 2652): a conversation by voice in the chat, through Cadence's Gemini Live. "Call Dot" in the chat's
// ⋯ menu starts it (item 2744; the composer's Talk button before): the page asks the daemon whether Talk can start (the
// owner's switch, Cadence on this Mac, the Google key), loads Cadence's own page client
// (`/voice/static/cadence-voice.js`), and opens `/api/voice/live`, whose first message is a one-use ticket the daemon
// hands out for this chat (never in the address). What needs work becomes a run of the chat on the daemon; the voice
// says its steps and its answer, and the chat shows the run as for a typed message, also after the call ended. While
// the call is on, a call screen covers the page: the bot's face in a ring that swells with the sound (the microphone
// while the owner talks, the voice while it speaks), the voice's state, the call's clock, what Dot heard and what it
// says, Mute and End; Escape ends it and the focus stays inside it. A line that says why Talk cannot start, or why it
// ended, is shown and said with a voice of this Mac (readaloud.js): nothing starts in its place.
//
// The call screen's own settings (item 2767): the gear at its top right opens the "Voice settings" sheet (callsettings.js)
// with the voice, the speaking speed and the background, kept in this browser (talksettings.js). The voice and the speed
// go with the session's start, in the socket's address, and a change during the call is Cadence's `setVoice`, a new
// session in the new voice (the daemon takes a second socket of the same chat for it); the background changes at once.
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
import { backdropFor, createSettingsSheet } from "./callsettings.js";
import { icon } from "./icons.js";
import { voiceLanguage } from "./readaloud.js";
import { backgroundIsDark, loadSettings, saveSettings, socketVoice, withChoice } from "./talksettings.js";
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
 * @typedef {{ start(): Promise<void>, stop(): void, setVoice(voice: string): Promise<void> }} CadenceSession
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

/** The loudness of an RMS `rms` (0 to 1) on the ring's scale: -55 dB and quieter is 0, -5 dB and louder is 1. Pure. */
function ringLevel(rms) {
  if (!(rms > 0)) {
    return 0;
  }
  return Math.min(1, Math.max(0, (20 * Math.log10(rms) + 55) / 50));
}

/** The level shown next, from the one shown and the one heard: it rises fast and falls slowly, as a meter does. Pure. */
function easedLevel(shown, heard) {
  return shown + (heard - shown) * (heard > shown ? 0.35 : 0.1);
}

/** A call's clock, `m:ss`, or `h:mm:ss` past an hour. Pure. */
function callClock(seconds) {
  const whole = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(whole / 3600);
  const minutes = Math.floor((whole % 3600) / 60);
  const rest = String(whole % 60).padStart(2, "0");
  return hours > 0 ? `${hours}:${String(minutes).padStart(2, "0")}:${rest}` : `${minutes}:${rest}`;
}

const STILL = window.matchMedia("(prefers-reduced-motion: reduce)");

/**
 * The latest call of a page, with whether it is on its way from one run's page of its chat to the next: a call belongs to
 * the chat, not to the page of one run. The request the voice hands to Dot starts a run of the chat, the web goes on at
 * that run (the old page is torn down, the new one drawn), and the call must not end with the page that opened it. The
 * old page marks the call (`carryOn()`) before it goes on; the next page of the same chat takes it over in `createTalk`,
 * a page of another chat ends it there, and the router ends it when the owner leaves for any other page
 * (`endCallOnTheWay()`).
 * @type {{ threadId: string, talk: { dispose(): void }, onTheWay: boolean } | null}
 */
let latest = null;

/** End the call that was on its way to the chat's next page, which the owner left for a page that is not of the chat. */
export function endCallOnTheWay() {
  if (latest?.onTheWay) {
    latest.onTheWay = false;
    latest.talk.dispose();
  }
}

/** The RMS of what an analyser hears now. */
function heardNow(analyser, samples) {
  analyser.getFloatTimeDomainData(samples);
  let sum = 0;
  for (const sample of samples) {
    sum += sample * sample;
  }
  return Math.sqrt(sum / samples.length);
}

/**
 * Talk in the chat `threadId`, with `name` (the chat's bot, its team or Dot) and `face()` (a new face of it, `{ element,
 * dispose }`) on the call screen: `entry()` is the ⋯ menu's "Call <name>", `dispose()` ends a call that is on. Null for a
 * browser that cannot record the way Cadence does (no AudioWorklet, no microphone).
 * @param {string} threadId
 * @param {{ name: string, face: () => { element: Element, dispose: () => void } }} who
 */
export function createTalk(threadId, { name, face }) {
  if (!("AudioWorkletNode" in window) || !navigator.mediaDevices?.getUserMedia) {
    return null;
  }
  if (latest?.onTheWay) {
    if (latest.threadId === threadId) {
      // The chat went on at another of its runs: this page has the call, as the one before it had.
      latest.onTheWay = false;
      return /** @type {ReturnType<typeof createTalk>} */ (latest.talk);
    }
    endCallOnTheWay();
  }
  const state = el("p", { class: "call-state", role: "status" });
  const clock = el("p", { class: "call-clock", "aria-hidden": "true" });
  const heard = el("p", { class: "call-line call-heard" });
  const said = el("p", { class: "call-line call-said" });
  const muteMark = el("span", { class: "call-button-mark" }, icon("mic"));
  const mute = el(
    "button",
    { class: "call-button call-mute", type: "button", "aria-pressed": "false", "aria-label": t("talk.mute"), title: t("talk.mute") },
    muteMark,
    el("span", { class: "call-button-label" }, t("talk.muteShort")),
  );
  const end = el(
    "button",
    { class: "call-button call-end", type: "button", "aria-label": t("talk.endCall"), title: t("talk.endCall") },
    el("span", { class: "call-button-mark" }, icon("phone")),
    el("span", { class: "call-button-label" }, t("talk.end")),
  );
  const gear = el(
    "button",
    { class: "call-gear", type: "button", "aria-label": t("talk.settings"), title: t("talk.settings"), "aria-haspopup": "dialog", "aria-expanded": "false" },
    icon("settings"),
  );
  let backdrop = backdropFor("plain");
  const faceSlot = el("div", { class: "call-face" });
  const stage = el(
    "div",
    { class: "call-stage", "aria-hidden": "true" },
    el("span", { class: "call-ring call-ring-far" }),
    el("span", { class: "call-ring" }),
    faceSlot,
  );
  const screen = el(
    "div",
    { class: "call-screen", role: "dialog", "aria-modal": "true", "aria-label": t("talk.callWith", { name }), dataset: { state: "connecting" } },
    backdrop,
    gear,
    el(
      "div",
      { class: "call-card" },
      el("div", { class: "call-head" }, el("h2", { class: "call-name" }, name), state, clock),
      stage,
      el("div", { class: "call-captions" }, heard, said),
      el("div", { class: "call-controls" }, mute, end),
    ),
  );
  /** The session the call screen shows, once a start made one. @type {CadenceSession | null} */
  let voice = null;
  let shownFace = null;
  let back = null;
  /** The start in flight: the screen holds one at a time, so a second tap begins nothing. @type {Promise<void> | null} */
  let pending = null;
  /** The start the screen is on: disposing it makes every start still in flight stale, and it makes no session. */
  let wanted = 0;

  // The call screen's own settings (item 2767): what is chosen, what the live session speaks in, and the open sheet.
  let settings = loadSettings();
  let applied = socketVoice(settings);
  let applying = false;
  let switching = false;
  let sheet = null;

  // The page's sound in this session: its AudioContext, and the loudest the voice has been played.
  let context = null;
  let loudest = 0;
  const held = { stream: null };

  // The ring: the voice's level as Cadence's client last gave it, the microphone's as an analyser reads it each frame.
  let voiceLevel = 0;
  let shownLevel = 0;
  let analyser = null;
  let samples = null;
  let frame = 0;
  let ticker = 0;
  let since = 0;
  let muted = false;
  // Counts the screen's openings: the fade of a call that ended does not take away the screen of the next.
  let opened = 0;

  function paintState(words, stateName) {
    setText(state, words);
    screen.dataset.state = stateName;
  }

  /** The background the settings name, behind the card; every one but the plain surface is dark. */
  function paintBackdrop() {
    const next = backdropFor(settings.background);
    backdrop.replaceWith(next);
    backdrop = next;
    screen.toggleAttribute("data-dark", backgroundIsDark(settings.background));
  }

  /**
   * The voice and the speed the settings name, said to the live session: a new session in that voice (Cadence's
   * `setVoice`) whose ticket asks to join this call. One change at a time, and only the last choice counts.
   */
  async function applyVoice() {
    if (applying) {
      return;
    }
    applying = true;
    try {
      while (voice !== null && applied !== socketVoice(settings)) {
        const before = applied;
        applied = socketVoice(settings);
        switching = true;
        try {
          await voice.setVoice(applied);
        } catch (error) {
          applied = before;
          toast("error", t("talk.voiceFailed", { problem: error.message }));
          return;
        } finally {
          switching = false;
        }
      }
    } finally {
      applying = false;
    }
  }

  function choose(field, value) {
    settings = saveSettings(withChoice(settings, field, value));
    if (field === "background") {
      paintBackdrop();
    } else {
      applyVoice();
    }
  }

  function openSheet() {
    if (sheet !== null) {
      return;
    }
    sheet = createSettingsSheet(settings, choose, closeSheet);
    screen.append(sheet.scrim, sheet.sheet);
    gear.setAttribute("aria-expanded", "true");
    sheet.sheet.querySelector("[role=radio][tabindex='0']")?.focus({ preventScroll: true });
  }

  function closeSheet() {
    if (sheet === null) {
      return;
    }
    sheet.scrim.remove();
    sheet.sheet.remove();
    sheet = null;
    gear.setAttribute("aria-expanded", "false");
    gear.focus({ preventScroll: true });
  }

  /** A caption: a new line fades in; the same line growing, as the voice says more of it, does not flicker. */
  function caption(line, text) {
    const before = line.textContent ?? "";
    setText(line, text);
    if (text !== "" && !text.startsWith(before.slice(0, 12)) && !STILL.matches) {
      line.animate([{ opacity: 0.2, transform: "translateY(4px)" }, { opacity: 1, transform: "none" }], { duration: 220, easing: "ease-out" });
    }
  }

  function tick() {
    const mic = analyser === null || muted ? 0 : ringLevel(heardNow(analyser, samples));
    shownLevel = easedLevel(shownLevel, Math.max(mic, voiceLevel));
    stage.style.setProperty("--level", shownLevel.toFixed(3));
    frame = requestAnimationFrame(tick);
  }

  /** The microphone's analyser, on the session's own context, once the client has the stream. */
  function listen() {
    if (context === null || held.stream === null) {
      return;
    }
    try {
      analyser = context.createAnalyser();
      analyser.fftSize = 512;
      samples = new Float32Array(analyser.fftSize);
      context.createMediaStreamSource(held.stream).connect(analyser);
    } catch {
      // No ring for the microphone: the call goes on, the ring follows the voice alone.
      analyser = null;
    }
  }

  function startClock() {
    since = performance.now();
    setText(clock, callClock(0));
    ticker = window.setInterval(() => setText(clock, callClock((performance.now() - since) / 1000)), 1000);
  }

  function setMuted(on) {
    muted = on;
    for (const track of held.stream?.getAudioTracks() ?? []) {
      track.enabled = !on;
    }
    mute.setAttribute("aria-pressed", String(on));
    mute.setAttribute("aria-label", t(on ? "talk.unmute" : "talk.mute"));
    mute.title = t(on ? "talk.unmute" : "talk.mute");
    muteMark.replaceChildren(icon(on ? "micOff" : "mic"));
    screen.classList.toggle("muted", on);
  }

  /** The buttons Tab visits: the sheet's while it is open, the call's three (the gear, Mute and End) otherwise. */
  function tabStops() {
    return sheet === null ? [gear, mute, end] : [...sheet.sheet.querySelectorAll("button")].filter((button) => button.tabIndex >= 0);
  }

  function onKey(event) {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      // The sheet closes first; a second Escape ends the call.
      if (sheet === null) {
        stop();
      } else {
        closeSheet();
      }
      return;
    }
    if (event.key === "Tab") {
      // The focus stays on the call's buttons, or the sheet's, while they are on.
      event.preventDefault();
      const stops = tabStops();
      const at = stops.indexOf(/** @type {HTMLButtonElement} */ (document.activeElement));
      const next = event.shiftKey ? at - 1 : at + 1;
      stops[(next + stops.length) % stops.length].focus();
    }
  }

  function open() {
    opened += 1;
    back = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    shownFace = face();
    faceSlot.replaceChildren(shownFace.element);
    paintState(t("talk.connecting"), "connecting");
    setText(clock, "");
    setText(heard, "");
    setText(said, "");
    setMuted(false);
    paintBackdrop();
    shownLevel = 0;
    voiceLevel = 0;
    stage.style.setProperty("--level", "0");
    screen.classList.remove("leaving");
    document.body.append(screen);
    document.addEventListener("keydown", onKey, true);
    end.focus({ preventScroll: true });
    if (!STILL.matches) {
      frame = requestAnimationFrame(tick);
    }
  }

  function close() {
    closeSheet();
    document.removeEventListener("keydown", onKey, true);
    cancelAnimationFrame(frame);
    clearInterval(ticker);
    frame = 0;
    ticker = 0;
    analyser = null;
    samples = null;
    const leaving = shownFace;
    shownFace = null;
    const opening = opened;
    const gone = () => {
      leaving?.dispose();
      // A call started again while this one faded keeps the screen.
      if (opened === opening) {
        screen.remove();
      }
    };
    if (screen.isConnected && !STILL.matches) {
      screen.classList.add("leaving");
      Promise.all(screen.getAnimations().map((animation) => animation.finished)).then(gone, gone);
    } else {
      gone();
    }
    back?.focus({ preventScroll: true });
    back = null;
  }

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
    if (ending === null) {
      return;
    }
    report("ended", why);
    ending.stop();
    close();
  }

  function release() {
    context?.close().catch(() => undefined);
    context = null;
  }

  /**
   * A start the screen asked for: the readiness check, Cadence's client, then the session. One that outlived its screen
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
    // What the viewer has chosen now, which a tab of this browser may have changed since the screen was made.
    settings = loadSettings();
    applied = socketVoice(settings);
    const session = client({
      url: socketUrl(),
      voice: socketVoice(settings),
      firstMessage: async () => (await api.post("/voice/sessions", { thread_id: threadId, switch: switching })).ticket,
      onState: (stateName) => {
        if (voice !== session) {
          return;
        }
        if (stateName === "ended") {
          // The daemon ended the session and said why in its last line (a refusal of Google's, a long silence).
          const why = said.textContent;
          stop("ended");
          tell(why || t("talk.closed"));
          return;
        }
        if (STATES[stateName] !== undefined) {
          paintState(t(STATES[stateName]), stateName);
        }
      },
      onCaption: (who, text) => {
        if (voice === session) {
          caption(who === "user" ? heard : said, text);
        }
      },
      onLevel: (level) => {
        loudest = Math.max(loudest, level);
        voiceLevel = ringLevel(level);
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
    open();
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
    // nothing: say so now, not after a minute of a screen that says "Listening".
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
    if (muted) {
      setMuted(true);
    }
    listen();
    startClock();
    if (screen.dataset.state === "connecting") {
      paintState(t("talk.listening"), "listening");
    }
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

  gear.addEventListener("click", () => (sheet === null ? openSheet() : closeSheet()));
  mute.addEventListener("click", () => setMuted(!muted));
  end.addEventListener("click", () => stop());
  const talk = {
    entry: () => ({ label: t("talk.call", { name }), icon: "phone", run: () => start() }),
    /** The chat goes on at another of its runs: the page being torn down leaves the call that is on to the next one. */
    carryOn: () => {
      if (voice !== null && latest?.talk === talk) {
        latest.onTheWay = true;
      }
    },
    /** The page is torn down: the call ends with it, unless the chat is going on at another of its runs. */
    dispose: () => {
      if (!(latest?.talk === talk && latest.onTheWay)) {
        // A start still in flight is stale from here: it makes no session (item 2735).
        wanted += 1;
        stop();
      }
    },
  };
  latest = { threadId, talk, onTheWay: false };
  return talk;
}
