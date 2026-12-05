// Where a chat was being read (item 2576): the message at the top of the visible area, and how far the view sits below
// that message's top. One place per chat, in this browser. The part that decides is pure, so it runs under Node; the
// store is the browser's, and a store that throws leaves the place for this page only.

const KEY = "dot.readPlace";

/** @typedef {{ id: string, offset: number }} ReadPlace */

/**
 * @typedef {{ kind: "newest" }
 *   | { kind: "restore", id: string, offset: number }
 *   | { kind: "load", id: string, offset: number }} Opening
 */

/** @type {Map<string, ReadPlace>} */
const memory = new Map();

/**
 * The message that owns the top edge of the view. `messages` are top to bottom, their edges in the same coordinates as
 * `viewTop`. The offset is how far the view's top sits below the message's top (negative when the message starts a
 * little below the top, in a gap). Null when every message is above the view, or there are none.
 * @param {{ id: string, top: number, bottom: number }[]} messages
 * @param {number} viewTop
 * @returns {ReadPlace | null}
 */
export function placeAtTop(messages, viewTop) {
  for (const message of messages) {
    if (message.bottom > viewTop) {
      return { id: message.id, offset: Math.round(viewTop - message.top) };
    }
  }
  return null;
}

/**
 * The scroll offset that puts a message whose top is `messageTop` in the content at `offset` below the view's top.
 * @param {number} messageTop
 * @param {number} offset
 */
export function scrollTopFor(messageTop, offset) {
  return messageTop + offset;
}

/**
 * How far into its message the view steps once that message stands at the top: the kept offset, held inside the message
 * as it is drawn now (item 2667, the phone's `stepInto` in `ReadPlace.swift`, item 2639). A message drawn shorter than
 * when it was left, at another width or text size, keeps its last point at the top.
 * @param {ReadPlace} place
 * @param {number} height
 */
export function stepInto(place, height) {
  return Math.min(place.offset, Math.max(0, height - 1));
}

/**
 * The run a message id names: `u:<run>` is the owner's message, `r:<run>` the answer. Anything else names no run.
 * @param {string} id
 * @returns {string | null}
 */
export function runOfMessage(id) {
  if (typeof id !== "string" || (!id.startsWith("u:") && !id.startsWith("r:"))) {
    return null;
  }
  const run = id.slice(2);
  return run === "" ? null : run;
}

/**
 * Whether `place` is one that can be put back.
 * @param {ReadPlace | null | undefined} place
 * @returns {place is ReadPlace}
 */
function valid(place) {
  return place != null && typeof place.id === "string" && place.id !== "" && Number.isFinite(place.offset);
}

/**
 * What opening a chat does with a saved place. `runs` are the runs in the loaded window, the open one among them;
 * `messages` are message ids already drawn; `more` says older runs may still be unread. A message that is loaded is
 * restored, even when newer ones arrived after it. One whose run is not loaded yet, and older runs remain, is loaded
 * the way earlier activity is. One that is gone opens at the newest message.
 * @param {ReadPlace | null} place
 * @param {{ runs: string[], messages: string[], more: boolean }} loaded
 * @returns {Opening}
 */
export function openingPlace(place, loaded) {
  if (!valid(place)) {
    return { kind: "newest" };
  }
  if (loaded.messages.includes(place.id)) {
    return { kind: "restore", id: place.id, offset: place.offset };
  }
  const run = runOfMessage(place.id);
  if (run !== null && loaded.runs.includes(run)) {
    return { kind: "restore", id: place.id, offset: place.offset };
  }
  if (run !== null && loaded.more) {
    return { kind: "load", id: place.id, offset: place.offset };
  }
  return { kind: "newest" };
}

/** The places this browser holds, or null when the store cannot be read. */
function stored() {
  try {
    const raw = localStorage.getItem(KEY);
    if (raw === null) {
      return {};
    }
    const parsed = JSON.parse(raw);
    return parsed !== null && typeof parsed === "object" ? parsed : {};
  } catch {
    return null;
  }
}

/**
 * The place saved for the chat `threadId`, or null when none was, or it cannot be read.
 * @param {string} threadId
 * @returns {ReadPlace | null}
 */
export function readPlace(threadId) {
  const all = stored();
  if (all !== null) {
    const record = /** @type {ReadPlace | undefined} */ (all[threadId]);
    if (valid(record)) {
      return { id: record.id, offset: record.offset };
    }
    if (all[threadId] === undefined && memory.has(threadId)) {
      return memory.get(threadId) ?? null;
    }
    return null;
  }
  return memory.get(threadId) ?? null;
}

/**
 * Keep `place` for the chat `threadId`. A store that throws keeps it for this page only.
 * @param {string} threadId
 * @param {ReadPlace} place
 */
export function writePlace(threadId, place) {
  memory.set(threadId, place);
  try {
    const all = stored() ?? {};
    all[threadId] = place;
    localStorage.setItem(KEY, JSON.stringify(all));
  } catch {
    // The page keeps the place in memory. The next open of this page still finds it; a reload does not.
  }
}

/**
 * Forget the place of the chat `threadId`, so the next open starts at the newest message.
 * @param {string} threadId
 */
export function forgetPlace(threadId) {
  memory.delete(threadId);
  try {
    const all = stored();
    if (all === null || all[threadId] === undefined) {
      return;
    }
    delete all[threadId];
    localStorage.setItem(KEY, JSON.stringify(all));
  } catch {
    // The page's own copy is already gone.
  }
}
