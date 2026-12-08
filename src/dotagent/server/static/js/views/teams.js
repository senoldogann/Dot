// A team's page (item 610, #/teams/<id>): the team's agents' faces over its name and what it is for, and a box for a
// message to the team, as an empty chat's screen: no button in its bar and nothing under the box. A message goes on in
// the team's main chat (item 2650, as a bot's goes on in its own, item 2609), and starts it when the team has none;
// every run of that chat is told that Dot leads the team: it hands each agent the part its role fits (`message_agent`)
// and puts their answers together. The group's menu in the sidebar holds what the bar did: Start fresh leaves the main
// chat for an empty one, Group settings (#/teams/<id>/edit, this page with its editor open) changes the team's name,
// purpose and agents, and Remove takes the team away and nothing else: its agents and its chats stay. A team with no
// agent left says so and takes no message.

import { actorFace, rememberLook, setActorState, teamDuo, teamFaces } from "../actors.js";
import { api, TEAMS_CHANGED_EVENT } from "../api.js";
import { el } from "../dom.js";
import { icon } from "../icons.js";
import { touchFirst, trackHeight } from "../layout.js";
import { chatLoading, errorPanel } from "../panels.js";
import { setStageTitle, setStageTools } from "../stage.js";
import { onLifecycle, onLiveRead } from "../state.js";
import { teamForm } from "../teamform.js";
import { attempt } from "../ui.js";
import { startComposer } from "./agents.js";
import { WORKING_STATES } from "../runstates.js";
import { t, tCount } from "../i18n.js";

// How many of the team's agents the greeting shows the face of, the rest counted.
const MOST_FACES = 6;
// The team's runs are Dot's, with Dot's own bounds: the box starts where the home's does.
const DOTS_BOUNDS = { effort: null, approvals: null };
// The runs that have not ended.
const WORKING = WORKING_STATES;

/** Whether a chat of the team works now. */
function works(chats) {
  return chats.some((chat) => WORKING.has(chat.latest_status));
}

/** The team's greeting: its agents' faces, its name, what it is for and its agents by name, each a link to its page. */
function who(detail) {
  const { record, members, chats } = detail;
  const working = works(chats);
  return el(
    "div",
    { class: "home-who agent-who team-who" },
    teamFaces(record, working ? "working" : "idle", MOST_FACES),
    el("div", { class: "home-name" }, record.name),
    record.purpose === "" ? null : el("p", { class: "home-greeting" }, record.purpose),
    members.length === 0
      ? null
      : el(
          "ul",
          { class: "team-roster", "aria-label": t("views.teams.thePartOfName", { part: tCount(members.length, "views.teams.countAgent", "views.teams.countAgents"), name: record.name }) },
          members.map((member) =>
            el("li", null, el("a", { class: "chip", href: `#/agents/${member.id}`, title: member.role }, actorFace(member.id, "idle", member.look), el("span", null, member.name))),
          ),
        ),
  );
}

function mountPage(root, ctx, teamId) {
  let disposed = false;
  let ticket = 0;
  let composer = null;
  let form = null;
  let shownDetail = null;
  // Whether the top was drawn for a team with no agent left, without the box; null until it was drawn at all.
  let drawnEmpty = null;
  // The team's main chat (item 2650) as the daemon last named it, which the box goes on in; none after Start fresh,
  // until the next message starts the new one.
  let homeChat = null;
  // Whether the page was opened with its editor (#/teams/<id>/edit, from the sidebar's Group settings): saving or
  // leaving the editor goes on to the team's page itself.
  const editing = ctx.params[1] === "edit";
  function follow() {
    if (homeChat === null) {
      return { threadId: null, working: null };
    }
    // Waiting for the owner (blocked) is at work too: the message reaches that run, as in its chat.
    return { threadId: homeChat.id, working: WORKING.has(homeChat.latest_status) ? homeChat.latest_run_id : null };
  }
  // A message steered to the run at work, or queued for it, opens that chat, as on an agent's page.
  const opening = {
    ...ctx,
    steered: (runId) => ctx.navigate(`/runs/${runId}`),
    queued: (runId) => ctx.navigate(`/runs/${runId}`),
  };
  const top = el("div", { class: "home-start agent-top team-top" });
  // As an agent's page (item 1272): Dot's three dots while it is read, and the top kept in the middle of the room.
  const page = el("div", { class: "home agent-home team-home" }, chatLoading());
  const stopCentring = trackHeight(top, page, "--home-start-h");

  function stageOf(detail) {
    const { record } = detail;
    ctx.setTitle(t("views.teams.nameAgents", { name: record.name }));
    setStageTitle(teamDuo(record, "idle"), el("h1", { class: "stage-h1 stage-name" }, record.name));
    // An empty chat's bar holds no button: what it had is in the group's menu in the sidebar.
    setStageTools();
  }

  function closeForm() {
    delete page.dataset.editing;
    form = null;
  }

  function disposeComposer() {
    if (composer !== null) {
      composer.dispose();
      composer = null;
    }
  }

  /** What stands where the box would: a team with no agent left takes no message, and says how to give it one. */
  function emptyNote() {
    return el(
      "div",
      { class: "note warn team-empty", role: "status" },
      icon("alert"),
      el("span", { class: "grow" }, t("views.teams.thisTeamHasNoAgents")),
      el("button", { class: "btn sm", type: "button", onclick: () => attempt(edit) }, icon("pencil"), t("views.teams.edit")),
    );
  }

  function greet(detail) {
    disposeComposer();
    closeForm();
    for (const member of detail.members) {
      rememberLook(member.id, member.look);
    }
    // The box is off while there is no agent to lead: the page says so in its place.
    drawnEmpty = detail.members.length === 0;
    composer = drawnEmpty ? null : startComposer({ name: detail.record.name, bounds: DOTS_BOUNDS, owner: (threadId) => (threadId === null ? { team_id: detail.record.id } : {}), ctx: opening, follow });
    top.replaceChildren(who(detail), composer === null ? emptyNote() : composer.element);
    stageOf(detail);
  }

  async function edit() {
    // The agents are read again, so that one made a moment ago can be put in.
    const summaries = await api.get("/agents");
    const detail = shownDetail;
    disposeComposer();
    form = teamForm({
      team: detail.record,
      agents: summaries.map(({ record }) => record).filter((record) => record.id !== "dot"),
      onSaved: () => (editing ? ctx.navigate(`/teams/${detail.record.id}`) : attempt(reload)),
      onCancel: () => (editing ? ctx.navigate(`/teams/${detail.record.id}`) : greet(detail)),
    });
    top.replaceChildren(form.element);
    // The editor opens at the top of the page, not in the middle where the greeting stood (agent-home, app.css).
    page.dataset.editing = "";
    form.focus();
  }

  // The team as the daemon has it now; null when the page went or a later load
  // overtook this one. A team that is not there says so, and a failure takes the place of the page with a way to try
  // again.
  async function load() {
    const mine = ++ticket;
    try {
      const detail = await api.get(`/teams/${teamId}`);
      return disposed || mine !== ticket ? null : detail;
    } catch (error) {
      if (!disposed && mine === ticket) {
        page.replaceChildren(error.status === 404 ? gone() : errorPanel(error, () => attempt(reload)));
        setStageTitle(el("h1", { class: "stage-h1 stage-name" }, t("views.teams.team")));
        setStageTools();
      }
      return null;
    }
  }

  /** The page of a team that is not there (removed, here or in another window): where its chats and its agents are. */
  function gone() {
    return el(
      "div",
      { class: "card team-gone", role: "status" },
      el("div", { class: "empty" }, icon("alert"), el("div", { class: "row-title" }, t("views.teams.thisTeamIsGone")), el("div", { class: "muted" }, t("views.teams.itsAgentsAreStillYours")), el("a", { class: "btn", href: "#/agents" }, t("views.teams.backToTheAgents"))),
    );
  }

  /** Draw a read: the main chat as the daemon names it now (a chat deleted or begun since is followed), and the top. */
  function paintLists(detail) {
    shownDetail = detail;
    homeChat = detail.home ?? null;
    if (top.parentNode !== page) {
      page.replaceChildren(top);
    }
  }

  let opened = false;

  // The whole page: the top built again (the box, after a save) and the lists.
  async function reload() {
    const detail = await load();
    if (detail !== null) {
      greet(detail);
      paintLists(detail);
      if (editing && !opened) {
        opened = true;
        await edit();
      } else if (composer !== null && !touchFirst()) {
        // On a touch screen the caret waits for a tap, as on the home (item 293).
        composer.focus();
      }
    }
  }

  // Only the lists and the faces' state, when a run starts or ends: a message being typed or an open form stays.
  async function refresh() {
    const detail = await load();
    if (detail === null) {
      return;
    }
    paintLists(detail);
    // A team that lost its last agent under the open page, or got one, is drawn again for it, but not over a form.
    if (form === null && (detail.members.length === 0) !== drawnEmpty) {
      greet(detail);
      return;
    }
    // The faces over its name work while one of its chats does.
    const stack = top.querySelector(".face-stack");
    if (stack !== null) {
      setActorState(stack, works(detail.chats) ? "working" : "idle");
    }
  }

  root.append(el("div", { class: "agent-page" }, el("a", { class: "back", href: "#/settings/agents" }, icon("arrowLeft"), t("views.teams.allAgents")), page));
  const stopLifecycle = onLifecycle((event) => {
    if (event.kind === "run_started" || event.kind === "run_finished") {
      attempt(refresh);
    }
  });
  // The team's lists and faces are read again each time the stream is live: a run that started while this page was
  // connecting sent no event it saw.
  const stopLive = onLiveRead(() => attempt(refresh));
  // Start fresh in the sidebar's menu leaves the main chat while this page is open: its box goes on in the team's new one
  // from then on, not in the chat just left (item 2650).
  const onTeamChanged = () => attempt(refresh);
  window.addEventListener(TEAMS_CHANGED_EVENT, onTeamChanged);
  attempt(reload);
  return () => {
    disposed = true;
    window.removeEventListener(TEAMS_CHANGED_EVENT, onTeamChanged);
    stopCentring();
    stopLifecycle();
    stopLive();
    disposeComposer();
  };
}

export function mount(root, ctx) {
  return mountPage(root, ctx, ctx.params[0]);
}
