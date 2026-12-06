// An agent's work, page by page, as DotNext's bot profile lists it (item 2035): its work orders (open, then
// finished), its objectives (active, then finished) and today's hand-offs (received, then sent to others, each newest
// first). Dot's pages hold everything: it hands every order out and keeps every objective. A team's pages (item 2289,
// #/teams/<id>/<kind>, `teamwork.js`) hold its agents' work together, as a group chat's profile does on the phone. Read
// only; each page reads again when a task starts or ends and when the stream comes back.

import { api } from "../api.js";
import { DOT_ID, orderOpen, scopedHandoffs, scopedObjectives, scopedOrders } from "../botwork.js";
import { el } from "../dom.js";
import { t } from "../i18n.js";
import { icon } from "../icons.js";
import { emptyPanel, errorPanel, loadingPanel, pageHead } from "../panels.js";
import { onLifecycle, onLiveRead } from "../state.js";
import { attempt } from "../ui.js";
import { objectiveRow, orderRow } from "../workorders.js";
import { messageRow } from "./team.js";

/** A group of rows under its heading, or nothing when it has none. */
function group(title, rows) {
  return rows.length === 0 ? null : el("section", { class: "agent-work-group" }, el("h2", { class: "section-label" }, title), el("div", { class: "card" }, ...rows));
}

/** The words of an empty objectives page: Dot keeps them all, an agent's and a team's are those their orders serve. */
function noObjectivesHow(scope) {
  if ("team" in scope) {
    return t("views.agentwork.noObjectivesTeam");
  }
  return scope.agent === DOT_ID ? t("views.agentwork.noObjectivesDot") : t("views.agentwork.noObjectivesAgent");
}

/** The page of `kind` ("orders", "objectives" or "handoffs") of `scope`, from what the daemon sends. */
async function body(kind, scope) {
  if (kind === "handoffs") {
    const team = await api.get("/team");
    const { received, sent } = scopedHandoffs(scope, team.messages);
    if (received.length + sent.length === 0) {
      return [emptyPanel("branch", t("views.agentwork.noHandoffs"), "team" in scope ? t("views.agentwork.noHandoffsTeam") : t("views.agentwork.noHandoffsHow"))];
    }
    return [
      group(t("views.agentwork.received"), received.map(messageRow)),
      group(t("views.agentwork.sent"), sent.map(messageRow)),
      el("p", { class: "muted agent-work-foot" }, t("views.agentwork.handoffsFoot")),
    ];
  }
  const orders = await api.get("/work-orders");
  if (kind === "orders") {
    const own = scopedOrders(scope, orders);
    if (own.length === 0) {
      return [emptyPanel("list", t("views.agentwork.noOrders"), t("views.agentwork.noOrdersHow"))];
    }
    return [group(t("views.agentwork.open"), own.filter(orderOpen).map(orderRow)), group(t("views.agentwork.finished"), own.filter((view) => !orderOpen(view)).map(orderRow))];
  }
  const objectives = scopedObjectives(scope, orders, await api.get("/objectives"));
  if (objectives.length === 0) {
    return [emptyPanel("target", t("views.agentwork.noObjectives"), noObjectivesHow(scope))];
  }
  return [
    group(t("views.agentwork.active"), objectives.filter((objective) => objective.status === "active").map(objectiveRow)),
    group(t("views.agentwork.finished"), objectives.filter((objective) => objective.status !== "active").map(objectiveRow)),
  ];
}

const TITLES = { orders: "workorders.workOrders", objectives: "views.agentwork.objectives", handoffs: "views.team.handoffs" };

/**
 * A page of work: `kind` of the scope `scopeOf()` reads (an agent's at once, a team's from its page), under a way back
 * to `back`.
 * @param {HTMLElement} root
 * @param {string} kind
 * @param {string} back
 * @param {() => Promise<import("../botwork.js").WorkScope>} scopeOf
 */
export function mountWork(root, kind, back, scopeOf) {
  let disposed = false;
  let ticket = 0;
  const holder = el("div", { class: "agent-work" }, loadingPanel());

  async function reload() {
    const mine = ++ticket;
    try {
      const parts = await body(kind, await scopeOf());
      if (!disposed && mine === ticket) {
        holder.replaceChildren(...parts.filter((part) => part !== null));
      }
    } catch (error) {
      if (!disposed && mine === ticket) {
        holder.replaceChildren(errorPanel(error, () => attempt(reload)));
      }
    }
  }

  root.append(el("a", { class: "back", href: back }, icon("arrowLeft"), t("views.agentwork.work")), pageHead(t(TITLES[kind]), null, null), holder);
  const stopLifecycle = onLifecycle((event) => {
    if (event.kind === "run_started" || event.kind === "run_finished") {
      attempt(reload);
    }
  });
  // The work is read again each time the stream is live: a run that started while this page was connecting sent no
  // event it saw.
  const stopLive = onLiveRead(() => attempt(reload));
  attempt(reload);
  return () => {
    disposed = true;
    stopLifecycle();
    stopLive();
  };
}

export function mount(root, ctx) {
  const agentId = ctx.params[0];
  return mountWork(root, ctx.params[1], `#/agents/${agentId}`, async () => ({ agent: agentId }));
}
