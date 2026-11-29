// The home page: Dot's presence (presence.js: the face in its state, a greeting) and one composer in the middle of the
// window. With Settings › General › Chat › Show the day in a new chat (item 640), one line of now over the composer and
// the Today strip under them. The recent runs live in the sidebar; a run that waits for an answer is listed under Waits
// for you, and its card stays in its own chat (item 434).

import { actorFace, DOT_ID } from "../actors.js";
import { AGENTS_CHANGED_EVENT, api, sharedGet } from "../api.js";
import { assistant, loadAssistant, onAssistant } from "../assistant.js";
import { messageText, readyToSend } from "../attachments.js";
import { AUTO_MODE, MESSAGE_MODES, optionRow, runChoices } from "../choices.js";
import { composerFrame, composerPill, modeCommands, NEW_CHAT_DRAFT } from "../composer.js";
import { el, modelName } from "../dom.js";
import { serviceWords } from "../errors.js";
import { dotName } from "../face.js";
import { buildFirstChat } from "../firstchat.js";
import { buildFirstSteps } from "../firststeps.js";
import { forgetLevel, KEPT_SPEED, ONE_MESSAGE, savedLevel, saveLevel } from "../efforts.js";
import { icon } from "../icons.js";
import { PHONE, touchFirst, trackHeight } from "../layout.js";
import { LOOP_HOW, LOOP_WORD, loopOf } from "../loops.js";
import { anchoredPopover } from "../popover.js";
import { splitQuote } from "../quotebutton.js";
import { readPref, removePref, writePref } from "../prefs.js";
import { HOME_DAY, settingValue } from "../appearance/settings.js";
import { buildAway } from "../away.js";
import { buildPresence, shownOwner } from "../presence.js";
import { providerLabel, providerOf } from "../providers.js";
import { KEPT_APPROVALS, KEPT_GOAL_MODE, standingPicker } from "../runmodes.js";
import { messageKeys } from "../sending.js";
import { onCompose } from "../shortcuts.js";
import { setStageGlass } from "../stage.js";
import { getSnapshot, loadModels, onChange } from "../state.js";
import { attempt, toast } from "../ui.js";
import { WORKING_STATES } from "../runstates.js";
import { attemptWithFallback } from "../modelrefused.js";
import { sendToWork } from "../sendwork.js";
import { emptyBoxWords } from "../composershape.js";
import { buildWelcome } from "../welcome.js";
import { homeIsEmpty, startersOf, WELCOME_KEY, welcomeText } from "../welcomewords.js";
import { t } from "../i18n.js";

const MAX_GOAL_PX = 320;

// The home's choices are this browser's: a reasoning level (per model), fast mode, an approval mode and goal mode are
// kept until changed again. The mode, the model, the agent, Keep going and a choice for one message are the new chat's
// own (item 397): kept as they are made, with its draft (composer.js), and put away with it once a message goes, so
// that a new chat left for another page shows them again; a new chat starts on Auto (item 495), the daemon's default
// model, Dot, Keep going off and no choice for one message.
const HOME_CHOICES_KEY = "dot.home.choices";
const FRESH_CHOICES = { mode: AUTO_MODE.id, model: "", agent: "", standing: false, once: null };

/** The new chat's own choices as last kept, or `FRESH_CHOICES` when none are kept or what is kept is not theirs. */
function readHomeChoices() {
  const stored = readPref(HOME_CHOICES_KEY);
  if (stored === null) {
    return FRESH_CHOICES;
  }
  try {
    const { mode: kept, model, agent, standing, once } = JSON.parse(stored);
    // Task was a new chat's mode before Auto (item 495), which settles a task unless the words ask only to look.
    const mode = kept === "task" ? AUTO_MODE.id : kept;
    if (
      MESSAGE_MODES.some((option) => option.id === mode) &&
      typeof model === "string" &&
      typeof agent === "string" &&
      typeof standing === "boolean" &&
      (once === null || ONE_MESSAGE.some((choice) => choice.id === once))
    ) {
      return { mode, model, agent, standing, once };
    }
  } catch (error) {
    console.warn("the new chat's choices could not be read and are dropped", error);
  }
  removePref(HOME_CHOICES_KEY);
  return FRESH_CHOICES;
}

/** Whether a message of the mode `id` carries its goal out, as a campaign does: a task, and Auto, whose campaign is a
 * task (item 495). */
function actsOnGoal(id) {
  return id === "task" || id === AUTO_MODE.id;
}

/** Keep the new chat's own choices, or put them away when they are a new chat's first ones. */
function keepHomeChoices(chosen) {
  if (Object.entries(FRESH_CHOICES).every(([name, value]) => chosen[name] === value)) {
    removePref(HOME_CHOICES_KEY);
  } else {
    writePref(HOME_CHOICES_KEY, JSON.stringify(chosen));
  }
}

const HOME_KEPT = {
  level: {
    read: savedLevel,
    write: (info, level) => {
      if (level === null) {
        forgetLevel(info);
      } else {
        saveLevel(info, level);
      }
    },
  },
  speed: KEPT_SPEED,
  approvals: KEPT_APPROVALS,
  goalMode: KEPT_GOAL_MODE,
};

/** The words in the home's empty box, with the name the owner calls Dot by (item 420), as a messaging app's few
 * (item 833); what the at sign and the slash open is the box's tooltip. */
function placeholderFor(name) {
  return emptyBoxWords(name, false);
}

/**
 * Where a message from the home goes: a message to Dot starts a chat of its own, as the home's box says. Only an agent
 * the owner picked has one lasting chat (items 1233 and 1279), which a message to it goes on in, to the run at work
 * there while there is one (items 898 and 1245). The chat of the latest activity is never taken for the owner's own:
 * it may be any old one (a project's left over), with the model of another day, so Dot's own chat opens from "Open
 * your chat with Dot", where the box is that chat's.
 */
function whereTo(summaries, actorId) {
  if (actorId === DOT_ID) {
    return { threadId: null, working: null };
  }
  const home = summaries.find((summary) => summary.record.id === actorId)?.home ?? null;
  if (home === null) {
    return { threadId: null, working: null };
  }
  return { threadId: home.id, working: WORKING_STATES.has(home.latest_status) ? home.latest_run_id : null };
}

/** `listener` is the home's face (presence.js `listen`): it hears the box and the send. */
function buildComposer(ctx, listener) {
  const start = readHomeChoices();
  const frame = composerFrame({
    label: t("views.runs.chat"),
    boxLabel: t("views.runs.goal"),
    placeholder: placeholderFor(dotName()),
    maxPx: MAX_GOAL_PX,
    commands: modeCommands(MESSAGE_MODES, (id) => choices.setMode(id)),
    send: submit,
    sendLabel: t("views.runs.start"),
    draftKey: NEW_CHAT_DRAFT,
    listener,
  });
  const { textarea: goal, attachments } = frame;
  // The name the box invites a message to, and the words again when the window crosses the phone's width.
  let called = dotName();
  const rephrase = () => {
    goal.placeholder = placeholderFor(called);
  };
  PHONE.addEventListener("change", rephrase);
  // The mode, the model with its reasoning and the Options (choices.js).
  const choices = runChoices({
    frame,
    modes: MESSAGE_MODES,
    kept: { ...HOME_KEPT, mode: start.mode, model: start.model, once: start.once },
    optionsTitle: t("views.runs.approvals"),
    more: () => [],
    onMode: modePicked,
    // HOME_KEPT keeps what it keeps as it is chosen; the new chat's own choices are kept here.
    onChange: keepChoices,
  });
  // A campaign checks its outcome itself, so goal mode does not apply to one; the switch only shows for a task. It is a
  // row of the Options menu's Execution group (item 353).
  const standing = standingPicker((on) => {
    choices.goalMode.setAvailable(!on);
    keepChoices();
  });
  choices.addExecutionItem(() => [standing.element]);
  // Only a task of Dot's keeps going, and goal mode waits while it does; a campaign sent on Auto is a task (item 495).
  function modePicked(id) {
    standing.setAvailable(actsOnGoal(id) && agentId === "");
    choices.goalMode.setAvailable(id !== "chat" && !standing.value());
    goal.focus();
  }
  // The agent the run is for (item 86): Dot, or one the owner made, with its still face and name on the pill and the
  // agents with their roles in its menu (item 115); the pill only shows once an agent exists. A campaign is Dot's own
  // work, so Keep going hides while an agent is picked.
  const agentPill = composerPill({ id: "agent", caption: t("views.runs.agent"), value: "Dot", icon: actorFace(DOT_ID, "idle", null) });
  agentPill.element.title = t("views.runs.theAgentThisTaskIs");
  agentPill.element.hidden = true;
  let agents = [];
  let agentId = "";
  // Until the agents are listed (and when they cannot be), the new chat keeps the agent it had: a choice made meanwhile
  // must not forget it.
  let listed = false;
  function chosenAgent() {
    return agents.find((candidate) => candidate.id === agentId) ?? null;
  }
  function paintAgent() {
    const chosen = chosenAgent();
    const name = chosen === null ? "Dot" : chosen.name;
    called = name;
    rephrase();
    agentPill.setValue(chosen === null ? "Dot" : chosen.name, "");
    agentPill.setIcon(chosen === null ? actorFace(DOT_ID, "idle", null) : actorFace(chosen.id, "idle", chosen.look));
    standing.setAvailable(chosen === null && actsOnGoal(choices.value().mode));
    agentMenu.repaint();
    paintConversation();
  }
  function pickAgent(id) {
    agentId = id;
    agentMenu.close();
    paintAgent();
    keepChoices();
    goal.focus();
  }
  function keepChoices() {
    const chosen = choices.value();
    const agent = listed ? agentId : start.agent;
    keepHomeChoices({ mode: chosen.mode, model: chosen.model ?? "", agent, standing: standing.value(), once: choices.armed() });
  }
  // Keep going as the new chat left it, where a task of Dot's may keep going; its agent once the agents are listed.
  if (start.standing && actsOnGoal(start.mode) && start.agent === "") {
    standing.set(true);
  }
  standing.setAvailable(actsOnGoal(start.mode) && start.agent === "");
  const agentMenu = anchoredPopover({
    anchor: agentPill.element,
    frame: frame.element,
    label: t("views.runs.agent"),
    build: () => [
      el(
        "div",
        { role: "listbox", "aria-label": t("views.runs.agent") },
        optionRow({ lead: actorFace(DOT_ID, "idle", null), label: "Dot", hint: "", selected: agentId === "", onPick: () => pickAgent("") }),
        ...agents.map((record) =>
          optionRow({ lead: actorFace(record.id, "idle", record.look), label: record.name, hint: record.role, selected: agentId === record.id, onPick: () => pickAgent(record.id) }),
        ),
      ),
    ],
  });
  // The conversation under the box (item 1245): the way back into the home chat of the one the box writes to. There is
  // no New chat here (item 1279): an agent has one chat, which the box goes on in.
  let summaries = [];
  const conversationLabel = el("span");
  const conversation = el("a", { class: "btn ghost sm agent-conversation", hidden: true }, icon("message"), conversationLabel);
  const conversationRow = el("div", { class: "row home-conversation" }, conversation);
  function paintConversation() {
    const actorId = agentId === "" ? DOT_ID : agentId;
    const summary = summaries.find((candidate) => candidate.record.id === actorId) ?? null;
    const home = summary?.home ?? null;
    conversation.hidden = home === null;
    if (home !== null) {
      conversation.setAttribute("href", `#/runs/${home.latest_run_id}`);
      conversation.title = home.title;
      conversationLabel.textContent = t("views.runs.openYourChatWithValue", { value: summary.record.id === DOT_ID ? called : summary.record.name });
    }
  }
  function readAgents() {
    return sharedGet("/agents").then((found) => {
      summaries = found;
      paintConversation();
      // Read: whether the way back into the chat shows is known.
      conversationRow.dataset.state = "read";
      return found;
    });
  }
  window.addEventListener(AGENTS_CHANGED_EVENT, readAgents);
  readAgents()
    .then((found) => {
      agents = found.map((summary) => summary.record).filter((record) => record.id !== "dot");
      listed = true;
      agentPill.element.hidden = agents.length === 0;
      // The agent the new chat had, while it is still one of them; its choices then keep the one shown.
      if (start.agent !== "") {
        agentId = agents.some((record) => record.id === start.agent) ? start.agent : "";
        paintAgent();
        keepChoices();
      }
      agentMenu.repaint();
    })
    .catch((error) => {
      console.warn("the agents could not be listed", error);
    });

  // The message whose sending failed and where it went (item 1245), so that sent again it goes there with its key.
  let unsent = null;
  // True from the moment a run is being started until the answer is in: Enter does not look at the disabled button, so
  // a second press must be refused here, or one goal would start two runs.
  let starting = false;
  const keys = messageKeys();
  // The approval mode a send from outside the box asks for, in place of the box's choice; null otherwise.
  let sentApprovals = null;
  // The model a message is sent on in place of the box's, when its refusal's button sends it on the default; null otherwise.
  let modelInstead = null;

  async function submit() {
    if (starting) {
      return;
    }
    // A message of files alone goes too (item 445): a pasted text or a picture sent without a word typed.
    const text = messageText(goal.value, attachments);
    if (text === "") {
      goal.focus();
      return;
    }
    // "/loop 30m <message>" (item 400): the message starts the chat, and a schedule of the chat asks it again on that
    // rhythm, as "/loop" in the box of a run makes one (item 281).
    // A command is read from the words typed, not from a quote at the start of the box (item 1972).
    const typed = splitQuote(text).words.trim();
    const loop = loopOf(typed);
    if (loop === null && LOOP_WORD.test(typed)) {
      toast("error", LOOP_HOW);
      goal.focus();
      return;
    }
    if (!readyToSend(attachments)) {
      return;
    }
    starting = true;
    frame.sendButton.disabled = true;
    listener.sending();
    try {
      await attemptWithFallback(async () => {
        // A kept reasoning level is checked against the model's own, so the models are known first.
        await choices.ready();
        // The conversation as the daemon names it now (item 1245): its run may have ended, or the chat gone, since the
        // home was drawn. Keep going and a loop start work of their own, in a chat of their own.
        // A message sent again after an answer that was lost goes where its first sending went, with its key (item 189).
        const where =
          unsent !== null && unsent.text === text
            ? unsent.where
            : loop !== null || standing.value()
              ? { threadId: null, working: null }
              : whereTo(agentId === "" ? [] : await api.get("/agents"), agentId === "" ? DOT_ID : agentId);
        unsent = { text, where };
        const owner = { agent_id: agentId === "" ? null : agentId };
        const opening = { ...ctx, steered: (runId) => ctx.navigate(`/runs/${runId}`), queued: (runId) => ctx.navigate(`/runs/${runId}`) };
        const used =
          modelInstead === null
            ? choices
            : { ready: () => choices.ready(), value: () => ({ ...choices.value(), model: modelInstead }), sent: () => choices.sent() };
        if (await sendToWork({ where, text, choices: used, frame, owner, keys, ctx: opening })) {
          unsent = null;
          removePref(HOME_CHOICES_KEY);
          return;
        }
        const chosen = choices.value();
        const body = {
          goal: loop === null ? text : loop.message,
          mode: chosen.mode,
          model: modelInstead ?? chosen.model,
          effort: chosen.effort,
          speed: chosen.speed,
          once: chosen.once,
          approvals: sentApprovals ?? chosen.approvals,
          goal_mode: standing.value() ? null : chosen.goal_mode,
          standing: standing.value(),
          thread_id: where.threadId,
          attachments: attachments.ids(),
          ...owner,
          loop: loop === null ? null : loop.every,
          ...frame.picks.body(),
        };
        const created = await api.post("/runs", { ...body, key: keys.of("run", body) });
        keys.sent();
        choices.sent();
        frame.picks.sent();
        frame.clear();
        unsent = null;
        removePref(HOME_CHOICES_KEY);
        ctx.navigate(`/runs/${created.id}`);
      }, async (fallback) => {
        modelInstead = fallback;
        try {
          await submit();
        } finally {
          modelInstead = null;
        }
      });
    } finally {
      starting = false;
      frame.sendButton.disabled = false;
    }
  }

  const { pills } = choices;
  frame.options.append(pills.mode, agentPill.element, pills.model, pills.reasoning, pills.options);
  const stopStatus = onChange(choices.sync);
  return {
    // Keep going's line sits under the frame, not in it.
    element: el("div", { class: "composer-stack" }, frame.element, standing.note, conversationRow),
    focus: () => goal.focus(),
    // Put `text` in the box as if typed (a starter of the welcome, item 2184): the draft keeps it and the box fits it.
    fill: (text) => {
      goal.value = text;
      goal.dispatchEvent(new Event("input", { bubbles: true }));
      goal.focus();
      goal.setSelectionRange(text.length, text.length);
    },
    // Send `text` as the owner would, with the choices of the box but the approval mode `approvals` (the first
    // conversation's look, item 420, which starts in the mode its promises were said in).
    send: async (text, approvals) => {
      goal.value = text;
      sentApprovals = approvals;
      try {
        await submit();
      } finally {
        sentApprovals = null;
      }
    },
    rename: (name) => {
      called = name;
      rephrase();
      paintConversation();
    },
    dispose: () => {
      window.removeEventListener(AGENTS_CHANGED_EVENT, readAgents);
      PHONE.removeEventListener("change", rephrase);
      stopStatus();
      choices.dispose();
      agentMenu.dispose();
      frame.dispose();
    },
  };
}

/** Why the default model `main` cannot answer, as the providers' lists say (`loadModels`), or null when its provider
 * lists it. */
function mainProblem(providers, main) {
  const provider = providers.find((candidate) => candidate.provider === providerOf(main));
  const label = providerLabel(provider.provider);
  if (provider.problem === "no_key") {
    return t("views.runs.noLabelKeyIsSet", { label });
  }
  if (provider.problem === "key_refused") {
    return t("views.runs.labelRefusedTheKey", { label });
  }
  if (provider.error !== null) {
    return provider.error;
  }
  return provider.models.some((model) => model.ref === main) ? null : t("views.runs.labelDoesNotOfferIt", { label });
}

/**
 * The card that leads to a model while the default one cannot answer (item 333): its provider listed no models, or not
 * this one. Its ways are Settings › Models, Settings › Providers and `dotx setup`. It reads the list the composer reads,
 * and goes once the default model is one its provider lists; `data-state` says what it found (`ready` or `needed`).
 */
function buildSetup() {
  const what = el("p", null);
  const why = el("p", { class: "hint" });
  // The service's words as it recorded them, when the sentence above left its code and reference out (item 1136), in
  // the card's one fold with the other way to a model.
  const recorded = el("p", { class: "small muted", hidden: true });
  const element = el(
    "section",
    { class: "card home-setup", hidden: true, "aria-labelledby": "home-setup-title" },
    el("div", { class: "card-head" }, icon("alert"), el("span", { id: "home-setup-title", class: "grow" }, t("views.runs.setUpAModel"))),
    el(
      "div",
      { class: "card-pad home-setup-body" },
      what,
      why,
      el(
        "div",
        { class: "row home-setup-ways" },
        el("a", { class: "btn primary", href: "#/settings/models" }, t("views.runs.chooseAModel")),
        el("a", { class: "btn", href: "#/settings/keys" }, t("views.runs.addAKey")),
      ),
      el(
        "details",
        { class: "error-details" },
        el("summary", null, t("views.runs.details")),
        recorded,
        el("p", { class: "small muted" }, t("views.runs.anotherWayInTerminalRun"), el("code", null, "dotx setup"), t("views.runs.itChecksThisMacSaves")),
      ),
    ),
  );
  let providers = null;

  function sync(snapshot) {
    if (providers === null || snapshot.status === null) {
      return;
    }
    const main = snapshot.status.models.main;
    const problem = mainProblem(providers, main);
    element.dataset.state = problem === null ? "ready" : "needed";
    element.hidden = problem === null;
    if (problem !== null) {
      what.textContent = t("views.runs.newChatsStartOnModelname", { modelName: modelName(main), providerLabel: providerLabel(providerOf(main)) });
      const said = serviceWords(problem);
      why.textContent = said.text;
      recorded.textContent = said.details;
      recorded.hidden = said.details === "";
    }
  }

  loadModels()
    .then((found) => {
      providers = found;
      sync(getSnapshot());
    })
    .catch((error) => {
      console.warn("the model list is unavailable", error);
    });
  return { element, sync };
}

/** Keep the composer in sight while the owner writes in it and the block over it grows: the setup card and the first
 * conversation arrive after the page, and the block stands in the middle, so what lands over the box pushes it down, off
 * a short window, with the panel the owner has open over it. Returns the function that stops it. */
function keepComposerInSight(start, box) {
  const observer = new ResizeObserver(() => {
    if (box.contains(document.activeElement)) {
      box.scrollIntoView({ block: "nearest" });
    }
  });
  observer.observe(start);
  return () => observer.disconnect();
}

/** Whether Google is ready for Dot (signed in in Dot's browser, or lent by the owner's Chrome), or null when the
 * connections could not be read: the welcome's starters then offer neither Google's prompts nor its setup. */
async function googleReady() {
  try {
    const connections = await api.get("/connections");
    const google = connections.apps.find((app) => app.id === "google") ?? null;
    return google !== null && (google.state === "signed_in" || google.state === "lent");
  } catch (error) {
    console.warn("the connections are unavailable for the welcome's starters", error);
    return null;
  }
}

/**
 * What the home's greeting gives its place to: the first conversation when it is due (item 420), else Dot's welcome
 * while there is no chat (item 2184, with the first steps' view its starters are drawn from), else nothing. A Dot with a
 * chat forgets that it streamed the welcome, so that one emptied again streams it again.
 * @returns {Promise<{ kind: "first" | "greeting" } | { kind: "welcome", view: { steps: { id: string, done: boolean }[] } }>}
 */
async function homeOpening() {
  if (await firstChatDue()) {
    return { kind: "first" };
  }
  const view = await sharedGet("/assistant/first-steps");
  if (!homeIsEmpty(view)) {
    removePref(WELCOME_KEY);
    return { kind: "greeting" };
  }
  return { kind: "welcome", view };
}

/** Whether a first open is due its first conversation (item 420): Dot has not introduced itself, and there is no
 * chat yet. */
async function firstChatDue() {
  const names = assistant() ?? (await loadAssistant());
  if (names.introduced) {
    return false;
  }
  const chats = await api.get("/threads?limit=1");
  return chats.length === 0;
}

export function mount(root, ctx) {
  let disposed = false;
  let welcome = null;
  // On a phone a new chat's bar is a chat's (item 1123): its way back a pane of glass, and no ground under it.
  setStageGlass();
  // A new chat is the greeting and the composer alone, until Settings › General asks for the day: the now line over the
  // composer, and under it what schedules and campaigns did while the owner was away (item 466) over the Today strip.
  const day = settingValue(HOME_DAY) === "shown";
  const presence = buildPresence({ day });
  let first = null;
  // A message the owner sends ends the first conversation too.
  const listen = {
    ...presence.listen,
    sending: () => {
      presence.listen.sending();
      first?.sent();
    },
  };
  const composer = buildComposer(ctx, listen);
  const setup = buildSetup();
  // The setup card stands over the greeting, in the block the page keeps in the middle. What a run waits for is
  // answered in its own chat (item 434): the home lists it under Waits for you, which leads there.
  const start = el("div", { class: "home-start" }, setup.element, presence.element, composer.element);
  // Not asked for, the card is not built, so it reads nothing.
  const away = day ? buildAway() : null;
  const home = el(
    "div",
    { class: "home" },
    el("h1", { class: "visually-hidden" }, t("views.runs.chat")),
    start,
    away?.element ?? null,
    day ? presence.strip : null,
  );
  root.append(home);
  // What the greeting's place holds (`homeOpening`): the first conversation, Dot's welcome or the greeting itself.
  const opening = homeOpening();
  // What a Dot that started afresh has to set up (item 811), under the block in the middle while a step is left, so that
  // the greeting and the composer keep their place. While the welcome stands (item 2184) its starters lead to the setup,
  // and the card is left out; a daemon that cannot say what the opening is gets the card.
  const steps = buildFirstSteps((card) => {
    const place = () => {
      if (!disposed) {
        start.after(card);
      }
    };
    opening.then((found) => {
      if (found.kind !== "welcome") {
        place();
      }
    }, place);
  });
  // The greeting and the composer stand in the middle of the space under the top bar (item 124): the row above them
  // takes half of what their height leaves of it (app.css), so the page keeps that height as it changes.
  const stopCentring = trackHeight(start, home, "--home-start-h");
  const stopKeeping = keepComposerInSight(start, composer.element);
  const stopSetup = onChange(setup.sync);
  // On a touch screen the caret waits for a tap: a box that takes the focus opens the keyboard over the page (item 293).
  function offerCaret() {
    if (!touchFirst()) {
      composer.focus();
    }
  }
  const stopCompose = onCompose(offerCaret);
  offerCaret();
  const stopNames = onAssistant((names) => {
    composer.rename(names.name);
    presence.renamed();
  });
  // The first conversation stands in the place of the greeting, over the composer, once it is known to be due, and
  // Dot's welcome while there is no chat; a daemon that cannot say which is shown, and the home keeps its greeting.
  void attempt(async () => {
    const found = await opening;
    if (disposed) {
      return;
    }
    if (found.kind === "welcome") {
      showWelcome(found.view);
      return;
    }
    if (found.kind !== "first") {
      return;
    }
    first = buildFirstChat({
      startLook: (goal, approvals) => composer.send(goal, approvals),
      onSkipped: () => {
        first.element.replaceWith(presence.element);
        first.dispose();
        first = null;
      },
    });
    presence.element.replaceWith(first.element);
  });

  /** Dot's welcome in the place of the greeting, with its starters under the composer once the connections are read. */
  function showWelcome(view) {
    const shown = buildWelcome(welcomeText(dotName(), shownOwner()), (prompt) => composer.fill(prompt));
    welcome = shown;
    presence.showGreeting(shown.greeting);
    composer.element.after(shown.starters);
    void googleReady().then((google) => {
      if (!disposed) {
        shown.offer(startersOf(view, google));
      }
    });
  }
  return () => {
    disposed = true;
    welcome?.dispose();
    first?.dispose();
    steps.dispose();
    stopNames();
    stopCentring();
    stopKeeping();
    stopSetup();
    stopCompose();
    composer.dispose();
    presence.dispose();
    away?.dispose();
  };
}
