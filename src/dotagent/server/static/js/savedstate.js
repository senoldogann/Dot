// Which shown pages are saved (item 2867): the pages' Save button reads it once for every page of a chat, not once per
// page, and keeps it while the page is open. The Saved page forgets it when it changes what is saved.

import { api } from "./api.js";

/** @type {Set<string> | null} the ids of the current pages of the saved outputs, and of the pages saved here since */
let ids = null;
let loading = null;

async function load() {
  const saved = await api.get("/saved");
  ids = new Set(saved.map((output) => output.page_id));
}

/** Whether the page `pageId` is the current page of a saved output; false while the list cannot be read. */
export async function isSaved(pageId) {
  if (ids === null) {
    loading ??= load()
      .catch(() => undefined)
      .finally(() => {
        loading = null;
      });
    await loading;
  }
  return ids?.has(pageId) ?? false;
}

/** Save the page `pageId`; resolves to the saved output (the one it already was, when it was saved before). */
export async function savePage(pageId) {
  const output = await api.post("/saved", { page_id: pageId });
  ids?.add(pageId);
  ids?.add(output.page_id);
  return output;
}

/** Read the saved list again at the next ask: something changed what is saved. */
export function forgetSaved() {
  ids = null;
}
