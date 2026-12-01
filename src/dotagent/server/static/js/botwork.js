// What an agent's page lists of its work, as DotNext's bot profile does (item 2035, DotEngine's `botOrders`,
// `botObjectives` and `botHandoffs`), and a team's, its agents' together (item 2289, DotEngine's `WorkScope.group`): the
// same rules on both, so the two read alike. Pure, so it runs under Node.

/** Dot's id: the lead, which hands every order out and keeps every objective. */
export const DOT_ID = "dot";

/** @typedef {{ order: { agent_id: string, objective_id?: string | null, status: string } }} OrderLike */
/** @typedef {{ id: string, status: string }} ObjectiveLike */

/** The statuses of an order that is over. */
const OVER = new Set(["accepted", "cancelled"]);

/**
 * The orders of an agent: every one for Dot, the ones given to it for another agent.
 * @template {OrderLike} T
 * @param {string} agentId
 * @param {T[]} orders
 * @returns {T[]}
 */
export function agentOrders(agentId, orders) {
  return agentId === DOT_ID ? orders : orders.filter((view) => view.order.agent_id === agentId);
}

/**
 * Whether an order is not over yet.
 * @param {OrderLike} view
 */
export function orderOpen(view) {
  return !OVER.has(view.order.status);
}

/**
 * The objectives of an agent: every one for Dot, the ones its orders serve for another agent.
 * @template {ObjectiveLike} O
 * @param {string} agentId
 * @param {OrderLike[]} orders
 * @param {O[]} objectives
 * @returns {O[]}
 */
export function agentObjectives(agentId, orders, objectives) {
  if (agentId === DOT_ID) {
    return objectives;
  }
  const served = new Set(agentOrders(agentId, orders).map((view) => view.order.objective_id ?? null).filter((id) => id !== null));
  return objectives.filter((objective) => served.has(objective.id));
}

/**
 * The messages of the day to an agent and from it, each newest first.
 * @template {{ ts: number, from_id: string, to_id: string }} M
 * @param {string} agentId
 * @param {M[]} messages
 * @returns {{ received: M[], sent: M[] }}
 */
export function agentHandoffs(agentId, messages) {
  const newest = [...messages].sort((a, b) => b.ts - a.ts);
  return { received: newest.filter((message) => message.to_id === agentId), sent: newest.filter((message) => message.from_id === agentId) };
}

/**
 * The orders of a team (item 2289, DotEngine's `WorkScope.group`): those given to any of its agents, `ids`.
 * @template {OrderLike} T
 * @param {string[]} ids
 * @param {T[]} orders
 * @returns {T[]}
 */
export function teamOrders(ids, orders) {
  const members = new Set(ids);
  return orders.filter((view) => members.has(view.order.agent_id));
}

/**
 * The objectives a team's orders serve.
 * @template {ObjectiveLike} O
 * @param {string[]} ids
 * @param {OrderLike[]} orders
 * @param {O[]} objectives
 * @returns {O[]}
 */
export function teamObjectives(ids, orders, objectives) {
  const served = new Set(teamOrders(ids, orders).map((view) => view.order.objective_id ?? null).filter((id) => id !== null));
  return objectives.filter((objective) => served.has(objective.id));
}

/**
 * The messages of the day of a team, each newest first: those to any of its agents (from Dot, its lead, from another
 * of them or from an agent outside), then those its agents sent outside it, so that a message between two of them is
 * listed once.
 * @template {{ ts: number, from_id: string, to_id: string }} M
 * @param {string[]} ids
 * @param {M[]} messages
 * @returns {{ received: M[], sent: M[] }}
 */
export function teamHandoffs(ids, messages) {
  const members = new Set(ids);
  const newest = [...messages].sort((a, b) => b.ts - a.ts);
  return {
    received: newest.filter((message) => members.has(message.to_id)),
    sent: newest.filter((message) => members.has(message.from_id) && !members.has(message.to_id)),
  };
}

/** Whose work a page holds: an agent's (`agent`, its id) or a team's (`team`, its agents' ids). */
/** @typedef {{ agent: string } | { team: string[] }} WorkScope */

/**
 * The orders `scope` holds.
 * @template {OrderLike} T
 * @param {WorkScope} scope
 * @param {T[]} orders
 * @returns {T[]}
 */
export function scopedOrders(scope, orders) {
  return "team" in scope ? teamOrders(scope.team, orders) : agentOrders(scope.agent, orders);
}

/**
 * The objectives `scope` holds.
 * @template {ObjectiveLike} O
 * @param {WorkScope} scope
 * @param {OrderLike[]} orders
 * @param {O[]} objectives
 * @returns {O[]}
 */
export function scopedObjectives(scope, orders, objectives) {
  return "team" in scope ? teamObjectives(scope.team, orders, objectives) : agentObjectives(scope.agent, orders, objectives);
}

/**
 * The day's messages `scope` holds.
 * @template {{ ts: number, from_id: string, to_id: string }} M
 * @param {WorkScope} scope
 * @param {M[]} messages
 * @returns {{ received: M[], sent: M[] }}
 */
export function scopedHandoffs(scope, messages) {
  return "team" in scope ? teamHandoffs(scope.team, messages) : agentHandoffs(scope.agent, messages);
}

/**
 * What the three Work rows of an agent's or a team's page count: its open orders, its active objectives and today's
 * hand-offs.
 * @param {WorkScope} scope
 * @param {OrderLike[]} orders
 * @param {ObjectiveLike[]} objectives
 * @param {{ messages: { ts: number, from_id: string, to_id: string }[] }} team
 * @returns {{ error: null, orders: number, objectives: number, handoffs: number }}
 */
export function workCounts(scope, orders, objectives, team) {
  const { received, sent } = scopedHandoffs(scope, team.messages);
  return {
    error: null,
    orders: scopedOrders(scope, orders).filter(orderOpen).length,
    objectives: scopedObjectives(scope, orders, objectives).filter((objective) => objective.status === "active").length,
    handoffs: received.length + sent.length,
  };
}

/** @typedef {{ kind: string, count: number, limit: number }} OverloadReason */
/** @typedef {{ reasons: OverloadReason[] }} LoadLike */

/** The catalogue key of each reason a bot is overloaded (item 2067, the daemon's `OverloadReason`). */
const OVERLOAD_KEYS = /** @type {Record<string, import("./i18n.js").WordKey>} */ ({
  orders: "views.agents.overloadOrders",
  routines: "views.agents.overloadRoutines",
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
