// Why a bot is overloaded, as its page and the manager review say it (item 2067). Pure, so it runs under Node.

/** @typedef {{ kind: string, count: number, limit: number }} OverloadReason */
/** @typedef {{ reasons: OverloadReason[] }} LoadLike */

/** The catalogue key of each reason a bot is overloaded (item 2067, the daemon's `OverloadReason`). */
const OVERLOAD_KEYS = /** @type {Record<string, import("./i18n.js").WordKey>} */ ({
  orders: "views.agents.overloadOrders",
  done_share: "views.agents.overloadDoneShare",
});

/**
 * Why a bot is overloaded, as catalogue keys with their values, in the daemon's order; empty when it is not, when the
 * daemon sent no load (one from before item 2067), and for a reason this page does not know yet.
 * @param {LoadLike | null | undefined} load
 * @returns {{ key: import("./i18n.js").WordKey, values: { count: number, limit: number } }[]}
 */
export function overloadLines(load) {
  return (load?.reasons ?? [])
    .filter((reason) => reason.kind in OVERLOAD_KEYS)
    .map((reason) => ({ key: OVERLOAD_KEYS[reason.kind], values: { count: reason.count, limit: reason.limit } }));
}
