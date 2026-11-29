// The Ollama on this Mac stays in every model list while its server answers (ollamarules.js, item 2203): with no model
// for the list it says so, the models the configuration names that it lacks come with it, and it keeps its place.

import assert from "node:assert/strict";
import { test } from "node:test";

import { pickGroups, pullName, pullPercent, pullSuggestions, pullWords, SUGGESTED_PULLS, withOllama } from "../../src/dotagent/server/static/js/ollamarules.js";

const NO_CHAT_MODEL = "No chat model on this Mac's Ollama — pull one.";
const openai = { provider: "openai", models: [{ ref: "openai:gpt-5.5", tools: true }], error: null };
const google = { provider: "google", models: [{ ref: "google:gemini-3.8-flash", tools: true }], error: null };
// What the owner's Mac listed on 2026-11-29: the embedding model alone, which the daemon leaves out of the chat models.
const emptyOllama = { provider: "ollama", models: [], error: null, pull: true, missing: ["gemma4:cloud", "bonsai-2:9b"] };

test("an Ollama that answered with no model for the list stays, in its place, saying so, with what it lacks", () => {
  const groups = pickGroups([openai, emptyOllama, google], (model) => model.tools);
  assert.deepEqual(
    groups.map((group) => group.provider),
    ["openai", "ollama", "google"],
  );
  const ollama = groups[1];
  assert.deepEqual(ollama.models, []);
  assert.equal(ollama.why, NO_CHAT_MODEL);
  assert.deepEqual(ollama.pull, { missing: ["gemma4:cloud", "bonsai-2:9b"] });
});

test("an Ollama that has models keeps them, without the words of none, and its Pull with them", () => {
  const ollama = { provider: "ollama", models: [{ ref: "ollama:qwen3:8b", tools: true }, { ref: "ollama:phi:2b", tools: false }], error: null, pull: true, missing: [] };
  const [group] = pickGroups([ollama], (model) => model.tools);
  assert.deepEqual(
    group.models.map((model) => model.ref),
    ["ollama:qwen3:8b"],
  );
  assert.equal(group.why, null);
  assert.deepEqual(group.pull, { missing: [] });
  // A chat takes a model without tools too.
  const [chat] = pickGroups([ollama], () => true);
  assert.equal(chat.models.length, 2);
  // A list none of whose roles its models can take says so, not that it has no chat model.
  const [vision] = pickGroups([ollama], () => false);
  assert.deepEqual(vision.models, []);
  assert.equal(vision.why, "None of the models on this Mac's Ollama can do this — pull one that can.");
});

test("an Ollama that did not answer, or one off this Mac, is left out as any provider without models", () => {
  const down = { provider: "ollama", models: [], error: "connection refused", pull: false, missing: [] };
  assert.deepEqual(
    pickGroups([openai, down], (model) => model.tools).map((group) => group.provider),
    ["openai"],
  );
  const remote = { provider: "ollama", models: [], error: null };
  assert.deepEqual(
    pickGroups([remote, google], (model) => model.tools).map((group) => group.provider),
    ["google"],
  );
});

test("a list's own words for a provider it does not take are kept, and the Ollama comes last when it is listed last", () => {
  const groups = withOllama([{ provider: "openai", models: [], why: "answers only as an agent program" }], [openai, emptyOllama]);
  assert.equal(groups[0].why, "answers only as an agent program");
  assert.equal(groups.at(-1).provider, "ollama");
});

test("the dialog offers the missing models first, then the suggested ones, each once", () => {
  assert.deepEqual(pullSuggestions(["gemma4:cloud", "bonsai-2:9b"]), ["gemma4:cloud", "bonsai-2:9b", ...SUGGESTED_PULLS.filter((one) => one !== "gemma4:cloud")]);
  assert.deepEqual(pullSuggestions([]), SUGGESTED_PULLS);
});

test("a name typed with the provider's prefix or spaces is pulled by its own name", () => {
  assert.equal(pullName("  ollama:qwen3:8b "), "qwen3:8b");
  assert.equal(pullName("jaahas/qwen3.5-uncensored:9b"), "jaahas/qwen3.5-uncensored:9b");
  assert.equal(pullName("   "), "");
});

test("the progress is a share of the part downloaded once its size is known, else the step alone", () => {
  const pull = { model: "qwen3:8b", status: "pulling a1b2", completed: 250, total: 1000, error: null, done: false };
  assert.equal(pullPercent(pull), 25);
  assert.equal(pullWords(pull), "pulling a1b2 — 25%");
  const step = { ...pull, status: "pulling manifest", completed: 0, total: 0 };
  assert.equal(pullPercent(step), null);
  assert.equal(pullWords(step), "pulling manifest");
});
