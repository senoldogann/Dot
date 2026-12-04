// What a failure says to a person (item 625): a sentence that tells what happened and what to do, with the program's
// own words kept apart for the Details.

import assert from "node:assert/strict";
import test from "node:test";

import { explain, isStoppedResult, refusedModel, runFailure, serviceFailure, serviceWords, UNREACHABLE } from "../../src/dotagent/server/static/js/errors.js";

class ApiError extends Error {
  constructor(status, message, context = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.context = context;
  }
}

test("a request that got no answer says Dot could not be reached and what to do, the cause apart", () => {
  const found = explain(new ApiError(0, UNREACHABLE, { cause: "TypeError: Failed to fetch" }));
  assert.equal(found.text, "Could not reach Dot. Is it running? Open Dot again, or restart your Mac.");
  assert.equal(found.details, "TypeError: Failed to fetch");
});

test("a refusal of the daemon's own, with a message written for the person, is told as it was written", () => {
  const found = explain(new ApiError(409, "A task is still working. Stop it first."));
  assert.deepEqual(found, { text: "A task is still working. Stop it first.", details: "" });
});

test("a refusal written as a line of a log is told as a sentence, unless it begins with a name", () => {
  assert.equal(explain(new ApiError(409, "the browser cannot be switched while tasks are active")).text, "The browser cannot be switched while tasks are active.");
  assert.equal(explain(new ApiError(422, "config.toml could not be written")).text, "config.toml could not be written.");
  assert.equal(explain(new ApiError(422, "dotx is not installed")).text, "dotx is not installed.");
  assert.equal(explain(new ApiError(422, "Dot has no connected app of this name.")).text, "Dot has no connected app of this name.");
});

test("a fault of Dot's keeps its code and message for the Details and tells the person to try again", () => {
  const found = explain(new ApiError(500, "the store is busy"));
  assert.equal(found.text, "Dot ran into a problem and could not finish. Try again in a moment.");
  assert.equal(found.details, "500: the store is busy");
});

test("an AI service that failed or refused is said as the service's, its words under the Details", () => {
  const found = explain(new ApiError(502, "provider answered HTTP 401: invalid api key"));
  assert.match(found.text, /^The AI service didn't respond as expected\. Check its key in Settings › AI services/);
  assert.equal(found.details, "provider answered HTTP 401: invalid api key");
});

test("a setting the daemon names for the settings file stands under the Details, not in the sentence", () => {
  const found = explain(new ApiError(409, "Dot's browser works without a window, so there is nowhere to sign in", { setting: "[browser] headless = false" }));
  assert.equal(found.text, "Dot's browser works without a window, so there is nowhere to sign in.");
  assert.equal(found.details, "In the settings file: [browser] headless = false");
});

test("an answer with no message of Dot's, only a code, is not shown as a code", () => {
  const found = explain(new ApiError(404, "HTTP 404"));
  assert.match(found.text, /^Dot's answer was not what this page expected/);
  assert.equal(found.details, "HTTP 404");
});

test("an answer that does not recognise this browser says to sign in again", () => {
  const found = explain(new ApiError(401, "bad token"));
  assert.equal(found.text, "Dot does not recognise this browser. Sign in again.");
  assert.equal(found.details, "bad token");
});

test("a fault of the page itself is told as one, its name and message for the Details", () => {
  const found = explain(new TypeError("x is undefined"));
  assert.equal(found.text, "Something went wrong on this page. Reload the page and try again.");
  assert.equal(found.details, "TypeError: x is undefined");
});

test("a plain error written for the person is told as it was written, and a thing that is no error as a fault", () => {
  assert.deepEqual(explain(new Error("Say in a line what the version changes.")), {
    text: "Say in a line what the version changes.",
    details: "",
  });
  assert.equal(explain("boom").text, "Something went wrong on this page. Reload the page and try again.");
  assert.equal(explain(null).details, "null");
});

test("a model service's failure reads as its own sentence, the code and the log's reference kept for the Details", () => {
  const line = "provider answered HTTP 410: minimax-m2.7 was retired on November 9, 2026. Try glm-5.3-flash:cloud. (ref: 645db52d-ba1a-4da3-9645-f361963f8b37)";
  assert.deepEqual(serviceWords(line), {
    text: "minimax-m2.7 was retired on November 9, 2026. Try glm-5.3-flash:cloud.",
    details: line,
  });
  assert.deepEqual(serviceWords("provider answered HTTP 503"), { text: "The AI service couldn't complete the request. Error code: 503.", details: "provider answered HTTP 503" });
  assert.deepEqual(serviceWords("No OpenAI key is set."), { text: "No OpenAI key is set.", details: "" });
});

test("a 402 for credits held by requests still running reads as a limit reached, another 402 as a balance to top up", () => {
  const held = serviceFailure(
    "provider answered HTTP 402: This request would exceed your available credits given your current in-flight requests. Retry after in-flight requests settle, or add credits.",
  );
  assert.equal(held?.short, "Stopped: the AI service's limit was reached");
  const spent = serviceFailure("provider answered HTTP 402: This request requires more credits, or fewer max_tokens.");
  assert.equal(spent?.short, "Stopped: the AI service's balance or plan");
});

test("a message refused for its model names the model and the default model it may go on, and no other refusal is one", () => {
  const refusal = new ApiError(422, "openai:gpt-5.5 cannot answer this message: no openai key is set.", {
    model: "openai:gpt-5.5",
    problem: "no openai key is set",
    fallback: "ollama:gpt-oss",
  });
  assert.deepEqual(refusedModel(refusal), { model: "openai:gpt-5.5", fallback: "ollama:gpt-oss" });
  const nowhere = new ApiError(422, "x", { model: "openai:gpt-5.5", problem: "no openai key is set", fallback: null });
  assert.deepEqual(refusedModel(nowhere), { model: "openai:gpt-5.5", fallback: null });
  assert.equal(refusedModel(new ApiError(422, "the model does not offer fast mode", { model: "x:y" })), null);
  assert.equal(refusedModel(new ApiError(500, "x", { model: "a:b", problem: "p" })), null);
  assert.equal(refusedModel(new Error("x")), null);
  assert.equal(refusedModel(null), null);
});

test("a run that ended for a fault of the harness's says what happened, and its own words are the details (item 25)", () => {
  const internal = runFailure("Internal error: RuntimeError: boom", false);
  assert.equal(internal?.title, "The task stopped");
  assert.equal(internal?.short, "Stopped: Dot ran into a problem");
  assert.equal(internal?.details, "Internal error: RuntimeError: boom");
  assert.equal(runFailure("The model returned empty replies and did not finish.", false)?.short, "Stopped: the model gave no answer");
  assert.equal(runFailure("provider answered HTTP 402: no credit", false)?.title, "The AI service stopped this task");
});

test("words that begin in lower case are a line of a log, and a run whose end carried an error is one too", () => {
  assert.equal(runFailure("the scripted model failed on purpose", null)?.short, "Stopped: Dot could not finish");
  assert.equal(runFailure("The login page asked for a code.", true)?.short, "Stopped: Dot could not finish");
});

test("an agent's own report of what it could not do is its answer, and is not rewritten", () => {
  assert.equal(runFailure("I could not sign in: the site wants a code from your phone.", false), null);
  assert.equal(runFailure("", false), null);
  // Where the run's end is known to carry no error, a report that begins in lower case is still the agent's own words.
  assert.equal(runFailure("npm run build fails on Node 18, the lockfile is stale", false), null);
  assert.equal(runFailure("npm run build fails on Node 18, the lockfile is stale", null)?.short, "Stopped: Dot could not finish");
});

test("the daemon's two results of a stopped run, and a model's refusal, are told in plain words (item 1980, 1981)", () => {
  assert.equal(isStoppedResult("The run was stopped."), true);
  assert.equal(isStoppedResult("Emergency stop: every active run was stopped."), true);
  assert.equal(isStoppedResult("The daemon was shut down while this run was active."), true);
  assert.equal(isStoppedResult("I stopped early."), false);
  assert.equal(runFailure("The model declined this task (it refuses).", false)?.short, "Stopped: the model declined the task");
});
