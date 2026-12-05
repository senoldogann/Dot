// A team's page (item 610, #/teams/<id>): the team's agents' faces over its name and what it is for, a box for a message
// to the team, then the sections of an agent's page in its order (item 2289, the one profile the phone gives a bot and a
// group chat): its work (its agents' orders, objectives and hand-offs together), the schedules of its chats, and its
// earlier chats (item 2654: those Start fresh moved aside). A message goes on in the team's main chat (item 2650, as a
// bot's goes on in its own, item 2609), and starts it when the team has none; every run of that chat is told that Dot leads the team: it hands each agent the part its role
// fits (`message_agent`) and puts their answers together. The bar's Start fresh leaves the main chat for an empty one,
// Edit changes the team's name, purpose and agents, and Remove takes the team away and nothing else: its agents and its
// chats stay. A team with no agent left says so and takes no message.

import { actorFace, rememberLook, setActorState, teamDuo, teamFaces } from "../actors.js";
import { api } from "../api.js";
import { ago, clip, el, setText } from "../dom.js";
import { startFreshWithTeam } from "../fresh.js";
import { icon } from "../icons.js";
import { touchFirst, trackHeight } from "../layout.js";
import { chatLoading, errorPanel, statusBadge } from "../panels.js";
import { readFolds, writePref } from "../prefs.js";
import { setStageTitle, setStageTools } from "../stage.js";
import { onLifecycle, onLiveRead } from "../state.js";
import { teamForm } from "../teamform.js";
import { removeTeam } from "../botremoval.js";
import { attempt, toast } from "../ui.js";
import { agentScheduleRow, homeSection, startComposer, workSection } from "./agents.js";
import { workCounts } from "../botwork.js";
import { WORKING_STATES } from "../runstates.js";
import { t, tCount } from "../i18n.js";

const TITLE_CHARS = 90;
const LAST_CHARS = 140;
// How many of the team's agents the greeting shows the face of, the rest counted.
const MOST_FACES = 6;
// Which sections of a team's page are folded, kept per browser as an agent's page keeps its own.
const FOLDS_KEY = "dot.teamFolds";
// The team's runs are Dot's, with Dot's own bounds: the box starts where the home's does.
const DOTS_BOUNDS = { model: "", effort: null, approvals: null };
// The runs that have not ended.
const WORKING = WORKING_STATES;
// The sources of the chats Dot holds of its own work (its initiative's, its schedules', what it hands the bots, the code
// reviews), as Dot Next's `workSources`: not chats the owner held with the team.
const WORK_SOURCES = new Set(["initiative", "schedule", "team", "review"]);

/** The team's earlier chats (item 2654): its chats with the owner but its main chat, the ones Start fresh moved aside. */
function earlierChats(chats, home) {
  return chats.filter((chat) => chat.id !== home?.id && !WORK_SOURCES.has(chat.source));
}

/** A chat of the team in its list: its title as a link to the chat, how it stands, its last words and when it moved. */
function chatRow(chat) {
  return el(
    "div",
    { class: "list-row", dataset: { chat: chat.id } },
    el(
      "div",
      { class: "row-main" },
      el("div", { class: "row" }, el("a", { class: "row-title", href: `#/runs/${chat.latest_run_id}` }, clip(chat.title, TITLE_CHARS)), statusBadge(chat.latest_status)),
      chat.last_message === "" ? null : el("div", { class: "row-text muted" }, clip(chat.last_message, LAST_CHARS)),
      el("div", { class: "row-meta" }, el("span", null, ago(chat.updated_at))),
    ),
  );
}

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
  let folds = readFolds(FOLDS_KEY);
  // The team's main chat (item 2650) as the daemon last named it, which the box goes on in; none after Start fresh,
  // until the next message starts the new one.
  let homeChat = null;
  // The way back into it, under the box while there is one, as on an agent's page.
  const conversationLabel = el("span");
  const conversation = el("a", { class: "btn ghost sm agent-conversation", hidden: true }, icon("message"), conversationLabel);
  function paintConversation(record) {
    conversation.hidden = homeChat === null;
    if (homeChat !== null) {
      conversation.setAttribute("href", `#/runs/${homeChat.latest_run_id}`);
      conversation.title = clip(homeChat.title, TITLE_CHARS);
    }
    setText(conversationLabel, t("views.agents.openYourChatWithName", { name: record.name }));
  }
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
  const sections = el("section", { class: "home-today agent-sections", "aria-label": t("views.teams.theTeamSWork") });
  // As an agent's page (item 1272): Dot's three dots while it is read, and the top kept in the middle of the room.
  const page = el("div", { class: "home agent-home team-home" }, chatLoading());
  const stopCentring = trackHeight(top, page, "--home-start-h");

  function stageOf(detail) {
    const { record } = detail;
    ctx.setTitle(t("views.teams.nameAgents", { name: record.name }));
    setStageTitle(teamDuo(record, "idle"), el("h1", { class: "stage-h1 stage-name" }, record.name));
    setStageTools(
      // Start fresh (item 2650), only while there is a main chat to leave, with the phone's mark (item 2667).
      homeChat === null
        ? null
        : el("button", { class: "btn ghost sm team-fresh", type: "button", title: t("fresh.startFreshTitle"), onclick: () => attempt(() => startFresh(record)) }, icon("squarePen"), el("span", { class: "label" }, t("fresh.startFresh"))),
      el("button", { class: "btn ghost sm", type: "button", title: t("views.teams.changeTheTeamItsName"), "aria-label": t("views.teams.editTheTeam"), onclick: () => attempt(edit) }, icon("pencil"), el("span", { class: "label" }, t("views.teams.edit"))),
      el("button", { class: "btn ghost sm", type: "button", title: t("views.teams.removeTheTeamItsAgents"), "aria-label": t("views.teams.removeTheTeam"), onclick: () => attempt(remove) }, icon("trash"), el("span", { class: "label" }, t("views.teams.remove"))),
    );
  }

  /** Leave the team's main chat for an empty one (item 2650): the old chat stays among its chats. */
  async function startFresh(record) {
    await startFreshWithTeam(record.id);
    homeChat = null;
    paintConversation(record);
    stageOf(shownDetail);
    toast("ok", t("fresh.yourNextMessageStartsA", { name: record.name }));
    composer?.focus();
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
    top.replaceChildren(who(detail), composer === null ? emptyNote() : composer.element, conversation);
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
      onSaved: () => attempt(reload),
      onCancel: () => greet(detail),
    });
    top.replaceChildren(form.element);
    // The editor opens at the top of the page, not in the middle where the greeting stood (agent-home, app.css).
    page.dataset.editing = "";
    form.focus();
  }

  async function remove() {
    if (await removeTeam(shownDetail.record)) {
      ctx.navigate("/settings/agents");
    }
  }

  // The team as the daemon has it now, with the schedules of its chats and what its agents are handed and pass on; null
  // when the page went or a later load overtook this one. A team that is not there says so, and a failure takes the
  // place of the page with a way to try again; a list of work that cannot be read says so in the Work section alone.
  async function load() {
    const mine = ++ticket;
    try {
      const [detail, schedules, work] = await Promise.all([
        api.get(`/teams/${teamId}`),
        api.get("/schedules"),
        Promise.all([api.get("/work-orders"), api.get("/objectives"), api.get("/team")]).then(
          (lists) => ({ lists, error: null }),
          (error) => ({ lists: null, error }),
        ),
      ]);
      const chats = new Set(detail.chats.map((chat) => chat.id));
      const scope = { team: detail.members.map((member) => member.id) };
      const counts = work.lists === null ? { error: work.error } : workCounts(scope, work.lists[0], work.lists[1], work.lists[2]);
      return disposed || mine !== ticket ? null : { ...detail, schedules: schedules.filter((view) => chats.has(view.record.thread_id)), work: counts };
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

  function toggleFold(key) {
    folds = { ...folds, [key]: folds[key] !== true };
    writePref(FOLDS_KEY, JSON.stringify(folds));
    if (shownDetail !== null) {
      paintLists(shownDetail);
    }
    sections.querySelector(`[data-section="${key}"] .home-today-title`)?.focus();
  }

  /** Switch one of its chats' schedules on or off, then show the lists as the daemon has them. */
  async function switchSchedule(record) {
    await api.post(`/schedules/${record.id}/${record.enabled ? "disable" : "enable"}`, null);
    toast("ok", record.enabled ? t("views.agents.nameIsSwitchedOff", { name: record.name }) : t("views.agents.nameIsSwitchedOn", { name: record.name }));
    await refresh();
  }

  function paintLists(detail) {
    shownDetail = detail;
    // The main chat as the daemon names it now: a chat deleted or begun since is followed.
    const had = homeChat !== null;
    homeChat = detail.home ?? null;
    paintConversation(detail.record);
    if (had !== (homeChat !== null) && form === null) {
      stageOf(detail);
    }
    const parts = [
      workSection(`#/teams/${detail.record.id}`, detail.work, () => attempt(reload)),
      homeSection(
        "schedules",
        t("views.agents.schedules"),
        detail.schedules.map((view) => agentScheduleRow(view, (record) => attempt(() => switchSchedule(record)))),
        folds,
        toggleFold,
      ),
      // The main chat is the box's and the way back under it (item 2650); here only the chats Start fresh moved aside
      // (item 2654), and no section while there are none.
      homeSection("chats", t("views.teams.earlierChats"), earlierChats(detail.chats, homeChat).map(chatRow), folds, toggleFold),
    ];
    sections.replaceChildren(...parts.filter((part) => part !== null));
    sections.hidden = sections.childElementCount === 0;
    if (top.parentNode !== page) {
      page.replaceChildren(top, sections);
    }
  }

  // The whole page: the top built again (the box, after a save) and the lists.
  async function reload() {
    const detail = await load();
    if (detail !== null) {
      greet(detail);
      paintLists(detail);
      // On a touch screen the caret waits for a tap, as on the home (item 293).
      if (composer !== null && !touchFirst()) {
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
  attempt(reload);
  return () => {
    disposed = true;
    stopCentring();
    stopLifecycle();
    stopLive();
    disposeComposer();
  };
}

export function mount(root, ctx) {
  return mountPage(root, ctx, ctx.params[0]);
}
