// What every page shares: the daemon status, the approvals that wait for an answer, and the live event stream.

import { api, eventNotShown, follow, FRESH_EVENT, QUIET_BREAK_MS, tellOutOfDate, unreachable } from "./api.js";
import { debounce, rememberModelLabels, visibleTicker } from "./dom.js";
import { t } from "./i18n.js";

const REFRESH_EVERY_MS = 15_000;
const LIVE_REFRESH_EVERY_MS = 60_000;
// After a break of the stream, or once the page is back in view, the network may not answer every request at once (a
// phone that wakes): for this long a read that got no answer is read again a moment later, quietly, and told only if it
// fails after that (item 286).
const SETTLE_MS = 10000;
const READ_AGAIN_AFTER_MS = 2500;
// A phone's network can take seconds to wake once the page is back in view or on the network (a VPN such as
// Tailscale): for this long after the return the connection is made again without a word, and a break is told only if
// the connection is still not there then (item 328). A page opened while the network wakes waits as long before it says
// that it connects (main.js).
export const RETURN_GRACE_MS = 8000;
// When the page last came back into view or onto the network.
let returnedAt = -Infinity;

/** When a break of a stream that began at `since` is told (`showFrom`): after a short break (item 286), or once the
 * grace after the page's return is over, whichever ends later (item 328). */
export function breakToldAt(since) {
  return Math.max(since + QUIET_BREAK_MS, returnedAt + RETURN_GRACE_MS);
}

const snapshot = {
  status: null,
  approvals: [],
  stream: "connecting",
  lastContact: /** @type {number | null} */ (null),
  // The daemon serves other pages than this one was loaded from (Dot was updated meanwhile, or the service worker
  // answered from a copy of an earlier build): it is loaded again to match them.
  outdated: false,
};
// The build of the pages this page was loaded from, which the daemon wrote in it as it served it (kept_pages.py): the
// one the daemon's status names (`pages` of `GET /status`) unless the page is out of date (item 328).
const OWN_PAGES = /** @type {HTMLMetaElement} */ (document.querySelector('meta[name="dot-pages"]')).content;

const changeListeners = new Set();
const lifecycleListeners = new Set();
// The reads of what a page shows, run again when the stream comes live and when it asks for them (item 2679).
const readListeners = new Set();
// What pages do on each live that is not a read of a list: a capture claimed, an outbox flushed.
const liveActions = new Set();

export function getSnapshot() {
  return snapshot;
}

function announce() {
  for (const listener of changeListeners) {
    listener(snapshot);
  }
}

/** Run `listener` whenever the status, the approvals or the stream state change. Returns the function that stops it. */
export function onChange(listener) {
  changeListeners.add(listener);
  return () => changeListeners.delete(listener);
}

/** Run `listener` for every run and approval event of the daemon. Returns the function that stops it. */
export function onLifecycle(listener) {
  lifecycleListeners.add(listener);
  return () => lifecycleListeners.delete(listener);
}

/**
 * Run `listener` — a read of what a page shows from the stream's events — whenever that read must be taken again: when
 * the lifecycle stream is live, the first time and after each break, and when the stream asks for the reads again (a
 * resync after it fell behind, a phone's late answer, a read that got no answer while the page settles). The stream
 * replays nothing, so an event published before the page followed it reaches no page: a list read once as the page
 * opened would keep a reading taken before that event, which is every page that lists what the daemon is doing (item
 * 2676's sidebar found it; this is the one registry they all read again through, item 2679). Nothing runs while the
 * stream stays up and no read is asked for, so a page that is merely open reads nothing again. Returns the function
 * that stops it.
 */
export function onLiveRead(listener) {
  readListeners.add(listener);
  return () => readListeners.delete(listener);
}

// The shell normally gets its first data just after the stream opens. If the stream is slow or the phone is
// offline, draw without it and still read again on its first live: the stream cannot replay a missed event.
const STREAM_HEAD_START_MS = 350;

/** Run a list's opening read and register its later reads. Opening and first live share one read when possible. */
export function readOnOpen(listener) {
  function read() {
    clearTimeout(opening);
    return listener();
  }
  const opening = setTimeout(
    () => {
      Promise.resolve().then(read).catch((error) => readFailed("readFailed.page", error));
    },
    snapshot.stream === "connecting" ? STREAM_HEAD_START_MS : 0,
  );
  const stop = onLiveRead(read);
  return () => {
    clearTimeout(opening);
    stop();
  };
}

/**
 * Run `listener` each time the lifecycle stream is live: when it first connects, and again after each break. An event
 * sent before the page followed the stream never reaches it (the stream replays nothing), so what the page does on an
 * event it also does then. This is for what a page does on a live that is not a read of a list; a list that must be
 * read again registers with `onLiveRead`, which also covers the reads a resync, a phone's late answer and a settling
 * page ask for. Returns the function that stops it.
 */
export function onLive(listener) {
  liveActions.add(listener);
  return () => liveActions.delete(listener);
}

// The newest read: an older one that answers after it shows nothing (the review of 2026-11-01: a card answered between
// two reads stood as waiting again until the next tick).
let reads = 0;

/** Read the status and the approvals that wait; each is shown as soon as it is read, so that one that fails does not
 * keep the other (the emergency stop's banner, the count of what waits) as it was (item 559). Throws what failed. */
export async function refresh() {
  const ticket = ++reads;
  const [status, approvals] = await Promise.allSettled([api.get("/status"), api.get("/approvals?status=pending&limit=100")]);
  if (ticket !== reads) {
    return;
  }
  if (status.status === "fulfilled") {
    snapshot.lastContact = Date.now();
    snapshot.status = status.value;
    rememberModelLabels(Object.entries(status.value.model_labels));
    snapshot.outdated = status.value.pages !== OWN_PAGES;
  }
  if (approvals.status === "fulfilled") {
    snapshot.approvals = approvals.value;
  }
  if (status.status === "fulfilled" || approvals.status === "fulfilled") {
    announce();
  }
  if (status.status === "rejected") {
    throw status.reason;
  }
  if (approvals.status === "rejected") {
    throw approvals.reason;
  }
}

// A read that fails is told as the pages tell theirs (item 559): the waiting pill, the tab's count and the emergency
// stop's banner would otherwise stand as they were while the page says it is live.
const refreshSoon = debounce(() => {
  refresh().catch((error) => readFailed("readFailed.status", error));
}, 120);

let modelsPending = null;

/** The models each provider offers; asked once, because providers can be slow to answer. */
export function loadModels() {
  if (modelsPending === null) {
    // The names the providers give their models are kept for every page that names one (item 1054).
    const reading = api.get("/models").then((providers) => {
      rememberModelLabels(providers.flatMap((provider) => provider.models.map((model) => [model.ref, model.label])));
      return providers;
    });
    modelsPending = reading;
    reading.catch(() => {
      if (modelsPending === reading) {
        forgetModels();
      }
    });
  }
  return modelsPending;
}

export function forgetModels() {
  modelsPending = null;
}

// Until when the page settles after a break or a return into view (`SETTLE_MS`).
let settlingUntil = 0;

function settle() {
  settlingUntil = Date.now() + SETTLE_MS;
}

/** Whether a read that failed with `error` is read again in a moment rather than told: one that got no answer while the
 * page settles. */
function readSoonInstead(error) {
  if (!unreachable(error) || Date.now() >= settlingUntil) {
    return false;
  }
  readAgainSoon();
  return true;
}

/**
 * Every page that follows the stream reads again what it shows, each even when one before it fails to; a read that
 * fails, at once or later, is told as a page's reads are (item 160), unless it got no answer while the page settles: it
 * is read again then (item 286).
 */
function readAgain() {
  for (const listener of readListeners) {
    Promise.resolve()
      .then(listener)
      .catch((error) => readFailed("readFailed.page", error));
  }
}

const readAgainSoon = debounce(readAgain, READ_AGAIN_AFTER_MS);

/**
 * Tell that a page could not read again what it shows, after an event of the stream, once the stream is live or when it
 * asks for the reads again: logged, and told in a toast while the stream is live (item 160). While the stream is down
 * the page says so already, and it reads again once the stream is back; a read that got no answer while the page
 * settles is read again a moment later (item 286). The page keeps what it showed. `what` is the catalogue key of what
 * could not be read ("readFailed.task").
 * @param {import("./i18n.js").WordKey} what
 * @param {unknown} error
 */
export function readFailed(what, error) {
  console.warn("Could not read page data again", { key: what, error });
  if (readSoonInstead(error)) {
    return;
  }
  if (snapshot.stream === "live") {
    const why = error instanceof Error ? error.message : String(error);
    tellOutOfDate(t("readFailed.toast", { what: t(what) }), why);
  }
}

/** Follow the lifecycle stream of the daemon until `signal` aborts; also refreshes on a timer as a safety net. */
export async function runLifecycle(signal, onAuthRejected) {
  const timer = visibleTicker(refreshSoon, REFRESH_EVERY_MS);
  signal.addEventListener("abort", () => timer.dispose(), { once: true });
  const onFocus = () => refreshSoon();
  window.addEventListener("focus", onFocus);
  signal.addEventListener("abort", () => window.removeEventListener("focus", onFocus), { once: true });
  // A list that the phone's copy answered while Dot was slow to is answered by Dot after all (item 1521): what was drawn
  // from the copy is read again.
  const onFresh = () => {
    refreshSoon();
    readAgainSoon();
  };
  window.addEventListener(FRESH_EVENT, onFresh);
  signal.addEventListener("abort", () => window.removeEventListener(FRESH_EVENT, onFresh), { once: true });
  const onBack = () => {
    if (document.visibilityState === "visible") {
      returnedAt = Date.now();
      settle();
      announce();
    }
  };
  document.addEventListener("visibilitychange", onBack);
  window.addEventListener("online", onBack);
  signal.addEventListener(
    "abort",
    () => {
      document.removeEventListener("visibilitychange", onBack);
      window.removeEventListener("online", onBack);
    },
    { once: true },
  );
  try {
    await follow({
      path: "/stream",
      after: 0,
      signal,
      isFinished: () => false,
      onContact: (at) => {
        snapshot.lastContact = at;
      },
      onState: (state) => {
        const back = state === "live" && snapshot.stream === "reconnecting";
        // The page settles as the stream comes back, before the pages read again: a read that got no answer in the
        // first moment is read again rather than told (item 286).
        if (back) {
          settle();
        }
        snapshot.stream = state;
        timer.setEvery(state === "live" ? LIVE_REFRESH_EVERY_MS : REFRESH_EVERY_MS);
        announce();
        if (state === "live") {
          refreshSoon();
          // Each listener runs even when one before it fails.
          for (const listener of liveActions) {
            try {
              listener();
            } catch (error) {
              console.warn("a listener of the live stream failed", error);
            }
          }
          // A list read while the page was still connecting may have missed an event that the stream never replays:
          // every page that lists what the daemon is doing reads again (item 2679). A reconnect is one live, so each
          // page reads once for it, not once for the live and once more for the break.
          readAgain();
        }
      },
      onMessage: (message) => {
        if (message.event === "resync") {
          // The stream fell behind and lost events: what every page shows is read again, as after a break.
          readAgain();
          refreshSoon();
          return;
        }
        // Each listener gets the event even when one before it fails to show it.
        for (const listener of lifecycleListeners) {
          try {
            listener(message.data);
          } catch (error) {
            eventNotShown("/stream", message, error);
          }
        }
        refreshSoon();
      },
    });
  } catch (error) {
    if (error.status === 401) {
      onAuthRejected();
      return;
    }
    throw error;
  }
}
