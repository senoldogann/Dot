// New chat from here (item 2862): which answers can start a chat, the key of the call, where the new chat opens and
// where the source's link leads. The call is `POST /api/threads/{id}/branch` (docs/daemon.md); what draws it is the
// answer's foot (messages.js) and the run page (views/run.js).

/**
 * Whether the answer of `run` can start a chat: a finished answer of the chat's own, not a helper's or one that failed or
 * was stopped, as the daemon holds.
 * @param {{ status: string, parent_run_id: string | null }} run
 */
export function canBranch(run) {
  return run.status === "done" && run.parent_run_id === null;
}

/**
 * The keys of the calls: one per answer, kept until its call went through, so that a press that is sent again after a
 * failure is the same call and makes one chat, never two.
 * @param {() => string} [makeKey]
 */
export function branchKeys(makeKey = () => crypto.randomUUID()) {
  /** @type {Map<string, string>} */
  const kept = new Map();
  return {
    /** @param {string} runId */
    of(runId) {
      const key = kept.get(runId) ?? makeKey();
      kept.set(runId, key);
      return key;
    },
    /** @param {string} runId */
    done(runId) {
      kept.delete(runId);
    },
  };
}

/**
 * Where the new chat opens: the run the daemon names (the copy of the answer), as every chat is opened.
 * @param {{ run_id: string }} made
 */
export function branchTarget(made) {
  return `/runs/${encodeURIComponent(made.run_id)}`;
}

/**
 * Where the link "From <chat>" leads: the source, at the answer the chat was started from.
 * @param {{ run_id: string }} origin
 */
export function originHref(origin) {
  return `#${branchTarget(origin)}`;
}
