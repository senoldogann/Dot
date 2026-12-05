import assert from "node:assert/strict";
import { test } from "node:test";

import {
  forgetPlace,
  openingPlace,
  placeAtTop,
  readPlace,
  runOfMessage,
  scrollTopFor,
  stepInto,
  writePlace,
} from "../../src/dotagent/server/static/js/readplace.js";

const messages = [
  { id: "u:run_a", top: 0, bottom: 40 },
  { id: "r:run_a", top: 48, bottom: 200 },
  { id: "u:run_b", top: 220, bottom: 260 },
];

test("the message that owns the top of the view is kept, with how far the view sits into it (item 2576)", () => {
  assert.deepEqual(placeAtTop(messages, 10), { id: "u:run_a", offset: 10 });
  assert.deepEqual(placeAtTop(messages, 100), { id: "r:run_a", offset: 52 });
  // The top falls in the gap under a message: the next message, a little below the top.
  assert.deepEqual(placeAtTop(messages, 40), { id: "r:run_a", offset: -8 });
  assert.equal(placeAtTop([], 0), null);
  assert.equal(placeAtTop(messages, 400), null, "every message is above the view");
  assert.equal(scrollTopFor(500, 20), 520);
  assert.equal(scrollTopFor(500, -8), 492);
});

test("the distance into a message is held inside it as it is drawn now (item 2667)", () => {
  assert.equal(stepInto({ id: "r:run_a", offset: 0 }, 400), 0);
  assert.equal(stepInto({ id: "r:run_a", offset: 357 }, 400), 357);
  assert.equal(stepInto({ id: "r:run_a", offset: 357 }, 120), 119, "a message drawn shorter keeps its last point at the top");
  assert.equal(stepInto({ id: "u:run_a", offset: -14 }, 60), -14, "a message a little below the top stays there");
});

test("a saved message that is loaded is restored, one that is only older is loaded, one that is gone opens at the newest", () => {
  const place = { id: "u:run_a", offset: 12 };
  assert.deepEqual(openingPlace(place, { runs: ["run_b"], messages: ["u:run_a"], more: false }), {
    kind: "restore",
    id: "u:run_a",
    offset: 12,
  });
  assert.deepEqual(openingPlace(place, { runs: ["run_a", "run_b"], messages: [], more: false }), {
    kind: "restore",
    id: "u:run_a",
    offset: 12,
  }, "the run is in the window, so its message will be drawn");
  // Newer messages arrived. The old one is still loaded, so the chat opens there, not on the newest.
  assert.deepEqual(openingPlace(place, { runs: ["run_a", "run_b", "run_c"], messages: ["u:run_a", "r:run_c"], more: false }).kind, "restore");
  assert.deepEqual(openingPlace(place, { runs: ["run_c"], messages: [], more: true }), { kind: "load", id: "u:run_a", offset: 12 });
  assert.deepEqual(openingPlace(place, { runs: ["run_c"], messages: [], more: false }), { kind: "newest" });
  assert.deepEqual(openingPlace(null, { runs: ["run_a"], messages: [], more: true }), { kind: "newest" });
  assert.deepEqual(openingPlace({ id: "s:12", offset: 4 }, { runs: ["run_a"], messages: [], more: true }), { kind: "newest" });
  assert.equal(runOfMessage("u:run_a"), "run_a");
  assert.equal(runOfMessage("r:run_a"), "run_a");
  assert.equal(runOfMessage("s:12"), null);
  assert.equal(runOfMessage("u:"), null);
});

test("the place is kept per chat, and a store that throws is not fatal", () => {
  const previous = globalThis.localStorage;
  try {
  const memory = new Map();
  globalThis.localStorage = {
    getItem(key) {
      return memory.has(key) ? memory.get(key) : null;
    },
    setItem(key, value) {
      memory.set(key, value);
    },
    removeItem(key) {
      memory.delete(key);
    },
  };
  writePlace("thr_a", { id: "u:run_a", offset: 12 });
  writePlace("thr_b", { id: "r:run_b", offset: 0 });
  assert.deepEqual(readPlace("thr_a"), { id: "u:run_a", offset: 12 });
  assert.deepEqual(readPlace("thr_b"), { id: "r:run_b", offset: 0 });
  forgetPlace("thr_a");
  assert.equal(readPlace("thr_a"), null);
  assert.deepEqual(readPlace("thr_b"), { id: "r:run_b", offset: 0 });

  globalThis.localStorage = {
    getItem() {
      throw new Error("blocked");
    },
    setItem() {
      throw new Error("blocked");
    },
    removeItem() {
      throw new Error("blocked");
    },
  };
  assert.doesNotThrow(() => writePlace("thr_c", { id: "u:run_c", offset: 4 }));
  assert.deepEqual(readPlace("thr_c"), { id: "u:run_c", offset: 4 });
  assert.doesNotThrow(() => forgetPlace("thr_c"));
  assert.equal(readPlace("thr_c"), null);

  globalThis.localStorage = {
    getItem() {
      return "{";
    },
    setItem() {},
    removeItem() {},
  };
  assert.equal(readPlace("thr_broken"), null);
  assert.equal(readPlace("nope"), null, "a place that was never written");
  assert.equal(openingPlace({ id: "", offset: 1 }, { runs: [], messages: [], more: true }).kind, "newest");
  assert.equal(openingPlace({ id: "u:run_a", offset: Number.NaN }, { runs: ["run_a"], messages: [], more: false }).kind, "newest");
  } finally {
    if (previous === undefined) {
      delete globalThis.localStorage;
    } else {
      globalThis.localStorage = previous;
    }
  }
});
