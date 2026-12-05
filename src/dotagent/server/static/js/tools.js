// One tool call of a run: a collapsed row that shows what ran and how it went, and opens to the arguments and output.

import { imageUrl } from "./api.js";
import { codeBlock } from "./codeblock.js";
import { clip, duration, el } from "./dom.js";
import { t, tCount, uiLocale } from "./i18n.js";
import { icon, toolIconName } from "./icons.js";
import { showImage } from "./ui.js";
import { showsWhy, whyText } from "./why.js";

/** The tool whose pictures stand as cards in the conversation (item 1969). */
export const GENERATED_PICTURE_TOOL = "generate_image";

const PRIMARY_KEYS = ["command", "url", "path", "query", "goal", "text", "name", "app", "ref", "title", "script", "key"];
const SUMMARY_CHARS = 200;
const TEXT_PREVIEW_CHARS = 6000;

// What a tool call is, in the words of a flow's summary (item 374): "Ran 2 commands and read 1 file".
const KIND_OF_TOOL = {
  shell: "command",
  // A terminal is opened on a command and typed into; reading it and closing it say nothing a count of them would.
  terminal_open: "command",
  terminal_send: "command",
  web_extract: "page",
  memory_update: "memory",
  schedule_delete: "schedule",
  schedule_watch: "schedule",
  read_file: "read",
  write_file: "write",
  edit_file: "write",
  web_search: "search",
  web_fetch: "page",
  schedule_create: "schedule",
  schedule_list: "schedule",
  memory_save: "memory",
};

/** What one tool call counted as in a flow's summary. */
export function callKind(tool) {
  if (Object.hasOwn(KIND_OF_TOOL, tool)) {
    return KIND_OF_TOOL[tool];
  }
  if (tool.startsWith("browser_")) {
    return "browser";
  }
  if (tool.startsWith("desktop_")) {
    return "desktop";
  }
  return "other";
}

// How each count reads, a whole clause in each language: the first part says what it did, the others go on with it
// ("Ran 2 commands and read 1 file").
const FLOW_WORDS = {
  command: (count) => tCount(count, "tools.flowCommandOne", "tools.flowCommandMany"),
  read: (count) => tCount(count, "tools.flowReadOne", "tools.flowReadMany"),
  write: (count) => tCount(count, "tools.flowWriteOne", "tools.flowWriteMany"),
  search: (count) => tCount(count, "tools.flowSearchOne", "tools.flowSearchMany"),
  page: (count) => tCount(count, "tools.flowPageOne", "tools.flowPageMany"),
  browser: (count) => tCount(count, "tools.flowBrowserOne", "tools.flowBrowserMany"),
  desktop: (count) => tCount(count, "tools.flowDesktopOne", "tools.flowDesktopMany"),
  schedule: (count) => tCount(count, "tools.flowScheduleOne", "tools.flowScheduleMany"),
  memory: (count) => tCount(count, "tools.flowMemoryOne", "tools.flowMemoryMany"),
  other: (count, alone) => (alone ? tCount(count, "tools.flowStepOne", "tools.flowStepMany") : tCount(count, "tools.flowOtherOne", "tools.flowOtherMany")),
};
// The order the parts are said in, whatever order the calls came in.
const FLOW_ORDER = ["command", "read", "write", "search", "page", "browser", "desktop", "schedule", "memory", "other"];

// The mark of each kind of call, as its rows wear it (icons.js `toolIconName`): a group of steps that is over wears the
// mark of the kind its summary starts with (item 402).
const KIND_ICONS = {
  command: "terminal",
  read: "eye",
  write: "file",
  search: "globe",
  page: "globe",
  browser: "globe",
  desktop: "monitor",
  schedule: "calendar",
  memory: "database",
  other: "wrench",
};

/** The mark of a group of calls — the terminal's for "Ran 2 commands and read 1 file" — or null when it holds no call. */
export function flowIcon(kinds) {
  const first = FLOW_ORDER.find((kind) => (kinds[kind] ?? 0) > 0);
  return first === undefined ? null : KIND_ICONS[first];
}

/** The summary of a group of calls — "Ran 2 commands and read 1 file" — or "" when it holds no call. */
export function flowWords(kinds) {
  const present = FLOW_ORDER.filter((kind) => (kinds[kind] ?? 0) > 0);
  const parts = present.map((kind) => FLOW_WORDS[kind](kinds[kind], present.length === 1));
  if (parts.length === 0) {
    return "";
  }
  const said = parts.length === 1 ? parts[0] : t("tools.flowAnd", { first: parts.slice(0, -1).join(", "), last: parts[parts.length - 1] });
  return `${said[0].toLocaleUpperCase(uiLocale())}${said.slice(1)}`;
}

/** The counts of the calls a group of steps made, by `callKind`. */
export function countKinds(tools) {
  const kinds = {};
  for (const tool of tools) {
    const kind = callKind(tool);
    kinds[kind] = (kinds[kind] ?? 0) + 1;
  }
  return kinds;
}

/** A short line for what the model asked the tool to do, taken from the most telling argument. */
export function describeArguments(args) {
  if (args === null || typeof args !== "object") {
    return "";
  }
  const action = typeof args.action === "string" ? args.action : "";
  for (const key of PRIMARY_KEYS) {
    const value = args[key];
    if (typeof value === "string" && value !== "") {
      return clip(`${action} ${value}`, SUMMARY_CHARS);
    }
  }
  return action;
}

function firstLine(text) {
  const line = text.split("\n").find((candidate) => candidate.trim() !== "");
  return line === undefined ? "" : clip(line, SUMMARY_CHARS);
}

// What a step shows of its command, its arguments and its result is a box of code with its head (item 537): the
// words of the part at its left, the wrap switch (the lines wrap from the start) and the copy of the whole of it.
function stepBlock(label, text, failed, copyText = text) {
  return codeBlock({ text, label, copyText, tone: failed ? "bad" : null, wrapped: true, className: "code-out" });
}

function textBlock(text, failed) {
  const view = stepBlock(failed ? t("tools.error") : t("tools.result"), text.length > TEXT_PREVIEW_CHARS ? text.slice(0, TEXT_PREVIEW_CHARS) : text, failed, text);
  if (text.length <= TEXT_PREVIEW_CHARS) {
    return view;
  }
  const more = el(
    "button",
    {
      class: "btn sm",
      type: "button",
      onclick: () => {
        view.querySelector("code").textContent = text;
        more.remove();
      },
    },
    t("tools.showAll", { count: text.length.toLocaleString(uiLocale()) }),
  );
  return el("div", { class: "stack tight" }, view, more);
}

/** A picture a tool returned as a small button that opens it full size: `label` names it, `full` the press. */
function thumbnail(name, label, full) {
  const image = el("img", { alt: label, loading: "lazy", decoding: "async" });
  const holder = el("button", { class: "shot", type: "button", "aria-label": full }, image);
  imageUrl(name).then(
    (url) => {
      image.src = url;
      holder.addEventListener("click", () => showImage(url, label));
    },
    (error) => {
      holder.replaceChildren(el("span", { class: "small muted" }, t("tools.imageUnavailable", { problem: error.message })));
      holder.disabled = true;
    },
  );
  return holder;
}

/**
 * A picture a run made (`generate_image`, item 1969), part of the answer: the picture itself at the width of the
 * conversation, no box round it, which opens full size on a press.
 */
export function pictureCard(name) {
  const image = el("img", { class: "shown-picture-image", alt: t("tools.pictureMade"), loading: "lazy" });
  const holder = el("button", { class: "shown-picture-open", type: "button", "aria-label": t("tools.pictureFull") }, image);
  imageUrl(name).then(
    (url) => {
      image.src = url;
      holder.addEventListener("click", () => showImage(url, t("tools.pictureMade")));
    },
    (error) => {
      holder.replaceChildren(el("span", { class: "small muted" }, t("tools.imageUnavailable", { problem: error.message })));
      holder.disabled = true;
    },
  );
  return el("figure", { class: "shown-picture" }, holder);
}

/** @typedef {{ run_id: string, ts: number, kind: string, data: Record<string, unknown> }} PictureEvent */

/**
 * The pictures the run `runId` made, for the strip under its answer (item 2432): the names `generate_image` gave back
 * in its results that succeeded, among `events` (the run's own and those of the runs it delegated to), in the order
 * they were made, each once; none until the run ended (its own `run_finished` is among them). A picture the run only
 * read (`read_file` of a PNG) or a screenshot is no picture it made. Pure.
 * @param {string} runId
 * @param {PictureEvent[]} events
 * @returns {string[]}
 */
export function madePictures(runId, events) {
  if (!events.some((event) => event.run_id === runId && event.kind === "run_finished")) {
    return [];
  }
  const made = events
    .filter((event) => event.kind === "tool_result" && event.data.tool === GENERATED_PICTURE_TOOL && event.data.ok === true)
    .sort((one, other) => one.ts - other.ts);
  const names = made.flatMap((event) => (Array.isArray(event.data.images) ? event.data.images : [])).filter((name) => typeof name === "string");
  return [...new Set(names)];
}

/**
 * The strip of the pictures a run made (`madePictures`), under its answer once it ended (item 2432): the thumbnails
 * the tool rows draw, side by side, scrolled sideways when they are more than the line holds; each opens full size on
 * a press. A picture is fetched once for the page (`imageUrl` keeps it by name, the card of it in the flow's fetch
 * too) and drawn only once it comes near what is seen (`loading: lazy`).
 * @param {string[]} names
 */
function pictureStrip(names) {
  return el("div", { class: "answer-pictures", role: "list", "aria-label": t("tools.picturesMade") }, ...names.map((name) => el("div", { role: "listitem" }, thumbnail(name, t("tools.pictureMade"), t("tools.pictureFull")))));
}

/** Put the strip of `names` under the answer `answer` (an `answerMessage`), over the row of its sources and its foot,
 * in place of one drawn before; nothing when the run made no picture. */
export function showPictures(answer, names) {
  answer.querySelector(":scope > .answer-pictures")?.remove();
  if (names.length === 0) {
    return;
  }
  const under = answer.querySelector(":scope > .answer-sources") ?? answer.querySelector(":scope > .answer-foot");
  under?.before(pictureStrip(names));
}

/** Why the step ran (item 468), with the way to the rules when one of them decided it. */
function whyLine(decision, flags) {
  return el(
    "p",
    { class: "small why-line" },
    whyText(decision, flags),
    decision.source === "rule" ? " " : null,
    decision.source === "rule" ? el("a", { class: "why-rules", href: "#/settings/rules" }, t("tools.rules")) : null,
  );
}

function section(title, content) {
  return el("div", null, el("div", { class: "row" }, el("h4", null, title)), content);
}

// What a row calls each of Dot's own tools (item 513): what it does, in a few words, rather than the name a model calls.
/** @type {Record<string, import("./i18n.js").WordKey>} */
const TOOL_WORDS = {
  shell: "tools.shell",
  terminal_open: "tools.terminalOpen",
  terminal_send: "tools.terminalSend",
  terminal_read: "tools.terminalRead",
  terminal_close: "tools.terminalClose",
  read_file: "tools.readFile",
  write_file: "tools.writeFile",
  edit_file: "tools.editFile",
  list_dir: "tools.listDir",
  search_files: "tools.searchFiles",
  find_files: "tools.findFiles",
  web_search: "tools.webSearch",
  web_fetch: "tools.webFetch",
  web_extract: "tools.webExtract",
  web_crawl: "tools.webCrawl",
  browser_open: "tools.browserOpen",
  browser_new_tab: "tools.browserNewTab",
  browser_snapshot: "tools.browserSnapshot",
  browser_find: "tools.browserFind",
  browser_links: "tools.browserLinks",
  browser_act: "tools.browserAct",
  browser_eval: "tools.browserEval",
  browser_scroll: "tools.browserScroll",
  browser_read_text: "tools.browserReadText",
  browser_screenshot: "tools.browserScreenshot",
  browser_wait_text: "tools.browserWaitText",
  browser_back: "tools.browserBack",
  browser_switch_tab: "tools.browserSwitchTab",
  browser_close_tab: "tools.browserCloseTab",
  browser_upload: "tools.browserUpload",
  browser_fill_login: "tools.browserFillLogin",
  browser_create_login: "tools.browserCreateLogin",
  browser_logins: "tools.browserLogins",
  desktop_apps: "tools.desktopApps",
  desktop_open_app: "tools.desktopOpenApp",
  desktop_read: "tools.desktopRead",
  desktop_screenshot: "tools.desktopScreenshot",
  desktop_snapshot: "tools.desktopSnapshot",
  desktop_act: "tools.desktopAct",
  desktop_clipboard_read: "tools.desktopClipboardRead",
  desktop_clipboard_write: "tools.desktopClipboardWrite",
  apple_script: "tools.appleScript",
  mail_read: "tools.mailRead",
  mail_search: "tools.mailSearch",
  calendar_events: "tools.calendarEvents",
  phone_calendar_events: "tools.phoneCalendarEvents",
  phone_calendar_add: "tools.phoneCalendarAdd",
  phone_reminder_add: "tools.phoneReminderAdd",
  phone_location: "tools.phoneLocation",
  phone_contacts_search: "tools.phoneContactsSearch",
  memory_save: "tools.memorySave",
  memory_search: "tools.memorySearch",
  memory_update: "tools.memoryUpdate",
  memory_forget: "tools.memoryForget",
  write_notes: "tools.writeNotes",
  update_plan: "tools.updatePlan",
  mark_plan_step: "tools.markPlanStep",
  skill: "tools.skill",
  delegate: "tools.delegate",
  message_agent: "tools.messageAgent",
  create_agent: "tools.createAgent",
  create_team: "tools.createTeam",
  consult: "tools.consult",
  notify: "tools.notify",
  show_page: "tools.showPage",
  show_cards: "tools.showCards",
  draft_message: "tools.draftMessage",
  ask_user: "tools.askUser",
  ask_secret: "tools.askSecret",
  finish: "tools.finish",
  use_tools: "tools.useTools",
  schedule_create: "tools.scheduleCreate",
  schedule_list: "tools.scheduleList",
  schedule_delete: "tools.scheduleDelete",
  schedule_watch: "tools.scheduleWatch",
  find_help: "tools.findHelp",
  code_fetch: "tools.codeFetch",
  add_proof: "tools.addProof",
  agents_now: "tools.agentsNow",
  assign_work: "tools.assignWork",
  browser_captcha: "tools.browserCaptcha",
  browser_console: "tools.browserConsole",
  browser_extract: "tools.browserExtract",
  browser_requests: "tools.browserRequests",
  browser_viewport: "tools.browserViewport",
  browser_extension_load: "tools.browserExtensionLoad",
  browser_extension_list: "tools.browserExtensionList",
  browser_extension_remove: "tools.browserExtensionRemove",
  chats: "tools.chats",
  code_run: "tools.codeRun",
  generate_image: "tools.generateImage",
  judge_items: "tools.judgeItems",
  mail_draft: "tools.mailDraft",
  meeting_join: "tools.meetingJoin",
  meeting_leave: "tools.meetingLeave",
  meeting_post: "tools.meetingPost",
  meeting_read: "tools.meetingRead",
  objective_add: "tools.objectiveAdd",
  objective_update: "tools.objectiveUpdate",
  objectives: "tools.objectives",
  pass_reply: "tools.passReply",
  pipeline_begin: "tools.pipelineBegin",
  pipeline_client: "tools.pipelineClient",
  pipeline_end: "tools.pipelineEnd",
  pipeline_outcome: "tools.pipelineOutcome",
  pipeline_view: "tools.pipelineView",
  react: "tools.react",
  read_agent_chat: "tools.readAgentChat",
  read_chat: "tools.readChat",
  recall: "tools.recall",
  recon: "tools.recon",
  review_work: "tools.reviewWork",
  safari_act: "tools.safariAct",
  safari_open: "tools.safariOpen",
  safari_read: "tools.safariRead",
  scope_add: "tools.scopeAdd",
  scope_list: "tools.scopeList",
  search_chats: "tools.searchChats",
  search_flights: "tools.searchFlights",
  security_scan: "tools.securityScan",
  send_to_chat: "tools.sendToChat",
  skill_save: "tools.skillSave",
  theme_apply: "tools.themeApply",
  theme_read: "tools.themeRead",
  theme_undo: "tools.themeUndo",
  todo_add: "tools.todoAdd",
  todo_drop: "tools.todoDrop",
  track_coding_work: "tools.trackCodingWork",
  vault_contacts: "tools.vaultContacts",
  wait_until: "tools.waitUntil",
  watch_video: "tools.watchVideo",
  work_orders: "tools.workOrders",
};

/** A name in words, its first letter capital: `draft_reply` reads "Draft reply". */
function sentence(name) {
  const words = name.replace(/[_-]+/g, " ").trim();
  return words === "" ? name : `${words[0].toUpperCase()}${words.slice(1)}`;
}

/** A server's name as a title: `microsoft-learn` reads "Microsoft Learn". */
function titled(name) {
  return name
    .split(/[_-]+/)
    .filter((word) => word !== "")
    .map((word) => `${word[0].toUpperCase()}${word.slice(1)}`)
    .join(" ");
}

/**
 * A task's words with the paths in it cut to their last two parts (item 669): a helper's row names what it is for, and
 * "/Users/dogan/Library/Application Support/Dot/workspace/housestory/brief.md" filled the row before the words that
 * said it. A path in backticks is cut whole, spaces and all; a bare one ends at a space. A path of two parts or fewer
 * stays as it is.
 */
export function shortPaths(text) {
  const cut = (path) => {
    const parts = path.split("/").filter((part) => part !== "");
    return parts.length <= 2 ? path : `…/${parts.slice(-2).join("/")}`;
  };
  return text.replace(/`(\/[^`\n]+)`/g, (_match, path) => `\`${cut(path)}\``).replace(/(^|\s)(\/(?:[^\s/]+\/){2,}[^\s/]*)/g, (_match, space, path) => `${space}${cut(path)}`);
}

/** What a tool's row calls it (item 513): one of Dot's in its own words ("Edit file"), an MCP tool by its server and
 * what it does, the server's name taken off the tool's own ("mcp__tavily__tavily_search" reads "Tavily · Search"), and
 * any other in words of its name. The name itself is the words' title. */
export function toolWords(tool) {
  if (Object.hasOwn(TOOL_WORDS, tool)) {
    return t(TOOL_WORDS[tool]);
  }
  const twin = opencodeTwin(tool);
  if (twin !== null && Object.hasOwn(TOOL_WORDS, twin)) {
    return t(TOOL_WORDS[twin]);
  }
  const mcp = /^mcp__(.+?)__(.+)$/.exec(tool);
  if (mcp === null) {
    return sentence(tool);
  }
  const [, server, name] = mcp;
  const own = server.replace(/-/g, "_").toLowerCase();
  const rest = name.toLowerCase().startsWith(`${own}_`) && name.length > own.length + 1 ? name.slice(own.length + 1) : name;
  return `${titled(server)} · ${sentence(rest)}`;
}

/**
 * The Dot tool that does what one of OpenCode's own tools does (item 2586), as `opencode_call` tells it on the Mac
 * (`agent/narration.py`): a run on a Zen free model calls "opencode_bash", which reads as Dot's "Command", not
 * "Opencode bash"; `null` for any other tool, or one of OpenCode's with no such twin.
 * @param {string} tool
 * @returns {string | null}
 */
function opencodeTwin(tool) {
  if (!tool.startsWith("opencode_")) {
    return null;
  }
  return OPENCODE_TWINS.get(tool.slice("opencode_".length)) ?? null;
}

/** @type {Map<string, string>} */
const OPENCODE_TWINS = new Map([
  ["bash", "shell"],
  ["read", "read_file"],
  ["edit", "edit_file"],
  ["write", "edit_file"],
  ["patch", "edit_file"],
  ["multiedit", "edit_file"],
  ["list", "list_dir"],
  ["glob", "search_files"],
  ["grep", "search_files"],
  ["webfetch", "web_fetch"],
  ["websearch", "web_search"],
  ["codesearch", "web_search"],
]);

/**
 * What a call a rule sent another way says it became (item 2452): a `delegate` the team's agents should take was sent to
 * the team instead, as the phone's row says; another call was sent another way.
 * @param {string} tool
 */
function steeredWord(tool) {
  return tool === "delegate" ? t("tools.steeredToTeam") : t("tools.steered");
}

/**
 * A row for a tool call, one line in line with its group's head (item 402): its mark (a spinner while it runs, then the
 * mark of its kind, in the failure's colour when it failed; item 403), what it did and the way into it. A command is the
 * command itself, its tool's name for screen readers alone and the policy's words its tooltip, since its mark says what
 * it is; a read or a write says Read, Write or Edit and what it acts on from the start ("Read notes.txt"), its mark
 * saying which it is, and keeps no tool's name (item 506), the policy's words taking that place once it is done;
 * another call keeps its tool's name beside its words. `finish(result)` fills in the outcome once the `tool_result` event
 * arrives.
 */
export function toolRow({ tool, args }) {
  const state = el("span", { class: "tool-state" }, el("span", { class: "spinner" }));
  const words = describeArguments(args);
  const kind = callKind(tool);
  const command = kind === "command";
  // Opened, a command shows the command itself rather than its arguments (item 506), as long as it carries nothing else
  // that matters (a working folder for one), and then its arguments show whole.
  const asked = typeof args === "object" && args !== null ? Object.entries(args) : [];
  const aside = asked.filter(([key, value]) => key !== "command" && value !== null && value !== undefined && value !== "");
  const plain = typeof args === "object" && args !== null && typeof args.command === "string" && aside.length === 0 ? args.command : null;
  // A read or a write is read as what it is by its mark and its words, so it keeps no tool's name (item 506).
  const named = words === "" || (!command && kind !== "read" && kind !== "write");
  // A read or a write says which it is before its result comes, so a call still running, or one cut off, is read as what
  // it was; the policy's words take its place once it is done.
  const spoken = kind === "read" ? "tools.readOf" : kind === "write" ? (tool === "edit_file" ? "tools.editOf" : "tools.writeOf") : null;
  const summary = el("span", { class: "tool-sum" }, spoken === null || words === "" ? words : t(spoken, { what: words }));
  const time = el("span", { class: "tool-time" });
  const badges = el("span", { class: "cluster" });
  const head = el(
    "summary",
    { class: "tool-head", title: tool },
    state,
    // The words name the tool, and the tool's own name is theirs to show on a hover (item 513).
    el("span", { class: named ? "tool-name" : "tool-name visually-hidden", title: tool }, toolWords(tool)),
    summary,
    badges,
    time,
    el("span", { class: "chev" }, icon("chevron")),
  );
  const body = el("div", { class: "tool-body" });
  const details = el("details", { class: command ? "tool command running" : "tool running" }, head, body);
  const shots = el("div", { class: "shots" });
  // Why a call at work has not come back, when it waits on the owner (item 2659: a desktop step waits for them to
  // step away from the Mac), said under its row while it waits.
  const why = el("div", { class: "tool-wait", hidden: true });
  const node = el("div", { class: "stack tight" }, details, why, shots);
  let result = null;
  let cut = false;
  let built = false;

  function buildBody() {
    built = true;
    const argsText = JSON.stringify(args, null, 2);
    // A call the policy or the owner refused (item 2245), or one a rule sent another way (item 2452), is not a tool that
    // failed: its words are what the call was told, drawn as such and not as the red of an error.
    const refused = result !== null && result.refused === true && !result.ok;
    const steered = result !== null && result.steered === true && !result.ok;
    // replaceChildren writes a null as the word "null": a section that is not there is left out before (item 472).
    const parts = [
      plain === null ? stepBlock(t("tools.sent"), argsText, false) : stepBlock(t("tools.commandLabel"), plain, false),
      result === null
        ? el("div", { class: "small muted" }, cut ? t("tools.cutOff") : t("tools.stillRunning"))
        : result.text === ""
          ? section(
              refused ? t("tools.refused") : steered ? steeredWord(tool) : result.ok ? t("tools.result") : t("tools.error"),
              el("div", { class: "small muted" }, t("tools.noText")),
            )
          : textBlock(result.text, !result.ok && !refused && !steered),
      result === null || !showsWhy(result.decision, result.kind) ? null : section(t("tools.whyItRan"), whyLine(result.decision, result.flags ?? [])),
    ];
    body.replaceChildren(...parts.filter((part) => part !== null));
  }

  details.addEventListener("toggle", () => {
    if (details.open && (!built || result !== null)) {
      buildBody();
    }
  });

  /** Say under the row why the call waits (`text`), or nothing once it no longer does (""). */
  function waiting(text) {
    why.textContent = text;
    why.hidden = text === "";
  }

  /** Whether the call is still at work: no result came back and the run did not cut it off. */
  function pending() {
    return result === null && !cut;
  }

  function finish(outcome) {
    result = outcome;
    waiting("");
    details.classList.remove("running");
    state.replaceChildren(icon(toolIconName(tool)));
    // A call the policy or the owner refused (item 2245) did not fail at its work: Dot stopped it. Its row keeps the
    // quiet of a call that did not run, and its own words say why on the hover.
    const refused = outcome.refused === true && !outcome.ok;
    // A call a rule sent another way (item 2452: a `delegate` the team's agents should take) did not fail either: its
    // row is as quiet, and says where the work went.
    const steered = outcome.steered === true && !outcome.ok;
    state.className = `tool-state ${refused || steered ? "refused" : outcome.ok ? "ok" : "bad"}`;
    if (refused || steered) {
      summary.className = "tool-sum refused";
    } else if (!outcome.ok) {
      summary.className = "tool-sum bad";
    } else if (!command && outcome.summary !== "") {
      summary.textContent = clip(outcome.summary, SUMMARY_CHARS);
    }
    // A command keeps its own words, what it came to its tooltip; a failure's first line is the tooltip of any call.
    if (steered) {
      badges.replaceChildren(el("span", { class: "badge" }, steeredWord(tool)));
    }
    head.title = refused
      ? `${t("tools.refused")}: ${firstLine(outcome.text) || tool}`
      : steered
        ? `${steeredWord(tool)}: ${firstLine(outcome.text) || tool}`
        : outcome.ok
        ? outcome.summary || tool
        : firstLine(outcome.text) || t("tools.failed");
    time.textContent = duration(outcome.seconds);
    // A picture the run made is an answer, drawn by its own card (`pictureCard`), not a thumbnail of the row.
    shots.replaceChildren(...(outcome.tool === GENERATED_PICTURE_TOOL ? [] : outcome.images.map((name) => thumbnail(name, t("tools.screenshot"), t("tools.screenshotFull")))));
    if (details.open) {
      buildBody();
    }
  }

  /** The run is over: a call that never reported back was cut off. Returns whether this one was. */
  function settle() {
    if (result !== null || cut) {
      return false;
    }
    cut = true;
    waiting("");
    details.classList.remove("running");
    state.replaceChildren(icon("alert"));
    state.className = "tool-state cut";
    badges.replaceChildren(el("span", { class: "badge b-warn" }, t("tools.cutBadge")));
    if (details.open) {
      buildBody();
    }
    return true;
  }

  return { node, finish, settle, waiting, pending };
}

/** Whether a step's message, with `calls` the names of the tools the step called, is said on the way to them (item
 * 1131): any call but the finish, which the answer says, and the reaction on your message. */
export function narrates(calls) {
  return calls.some((name) => name !== "finish" && name !== "react");
}
