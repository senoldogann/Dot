// Access (item 2623, the owner's ask of 2026-12-04): one page that says what Dot can reach, in three groups, each row with
// its state in plain words at its right: grey for how it stands, the accent for a step the owner can take. Every row is
// `GET /api/access` (item 2622), the same answer Dot Next draws. The iPhone's three rows are what the phone last told the
// Mac: the web cannot show iOS's question, so they are not links, but for "No iPhone paired", which opens Settings › Devices.

import { api } from "../api.js";
import { ago, el } from "../dom.js";
import { t } from "../i18n.js";
import { icon } from "../icons.js";
import { errorPanel, loadingPanel } from "../panels.js";
import { settingsHref } from "../settingstabs.js";
import { attempt } from "../ui.js";

// The rows in the page's three groups: the row's id, its mark, its name and its line in words and the page a tap opens (null: the
// iPhone's own, which only Dot Next connects).
const GROUPS = [
  [
    { id: "plugins", mark: "puzzle", name: t("access.plugins"), line: t("access.pluginsLine"), page: "connectors" },
    { id: "memory", mark: "brain", name: t("access.memory"), line: t("access.memoryLine"), page: "memory" },
    { id: "asks", mark: "hand", name: t("access.asks"), line: t("access.asksLine"), page: "rules" },
  ],
  [
    { id: "mail", mark: "mail", name: t("access.mail"), line: t("access.mailLine"), page: "connectors" },
    { id: "calendar", mark: "calendar", name: t("access.calendar"), line: t("access.calendarLine"), page: null },
    { id: "contacts", mark: "contact", name: t("access.contacts"), line: t("access.contactsLine"), page: null },
    { id: "passwords", mark: "key", name: t("access.passwords"), line: t("access.passwordsLine"), page: "vault" },
  ],
  [
    { id: "devices", mark: "smartphone", name: t("access.devices"), line: t("access.devicesLine"), page: "phone" },
    { id: "browser", mark: "globe", name: t("access.browser"), line: t("access.browserLine"), page: "browser" },
    { id: "location", mark: "target", name: t("access.location"), line: t("access.locationLine"), page: null },
  ],
];

// The states that are a step the owner can take, drawn in the accent.
const STEPS = new Set(["connect", "off_in_settings", "unknown", "no_phone", "on_mac"]);
// The iPhone's rows: a state of theirs that is not "no_phone" is the phone's, shown with when it told.
const IPHONE = new Set(["calendar", "contacts", "location"]);

// The words of each state that is not a count (roadmap item 2623's catalogue), and of each approval mode.
const STATE_WORDS = {
  none: "access.state.none",
  free_mode: "access.state.free_mode",
  on_mac: "access.state.on_mac",
  connected: "access.state.connected",
  while_open: "access.state.while_open",
  write_only: "access.state.write_only",
  approximate: "access.state.approximate",
  limited: "access.state.limited",
  connect: "access.state.connect",
  off_in_settings: "access.state.off_in_settings",
  restricted: "access.state.restricted",
  unknown: "access.state.unknown",
  no_phone: "access.state.no_phone",
  own_chrome: "access.state.own_chrome",
  your_chrome: "access.state.your_chrome",
  browser_off: "access.state.browser_off",
};
const MODE_WORDS = { supervised: "approvals.supervised", ask: "approvals.ask", auto: "approvals.auto", yolo: "approvals.yolo" };

/** A row's state in words (roadmap item 2623's catalogue); Dot Next's `accessWords` says the same. A state or a mode of
 * a newer daemon than this page is a dash, never taken for one it knows. */
function accessWords(row) {
  switch (row.state) {
    case "added":
      return row.count === 1 ? t("access.addedOne") : t("access.added", { count: row.count });
    case "items":
      return row.count === 1 ? t("access.itemsOne") : t("access.items", { count: row.count });
    case "notes":
      return row.count === 1 ? t("access.notesOne") : t("access.notes", { count: row.count });
    case "accounts":
      return row.count === 1 ? t("access.accountsOne") : t("access.accounts", { count: row.count });
    case "mode":
      return Object.hasOwn(MODE_WORDS, row.mode) ? t(MODE_WORDS[row.mode]) : "—";
    default:
      return Object.hasOwn(STATE_WORDS, row.state) ? t(STATE_WORDS[row.state]) : "—";
  }
}

function value(row, toCheck) {
  const words = row === undefined ? "…" : accessWords(row);
  const shown = toCheck > 0 ? t("access.toCheck", { words, count: toCheck }) : words;
  const step = row !== undefined && STEPS.has(row.state);
  return el("span", { class: step ? "settings-row-value access-step" : "settings-row-value" }, shown);
}

/** A row: a link to its page, or for an iPhone row a plain line (a link to Settings › Devices with no phone paired). */
function rowOf(spec, row, toCheck) {
  const words = el("span", { class: "settings-row-words" }, el("span", { class: "settings-row-label" }, spec.name), el("span", { class: "settings-row-line" }, spec.line));
  const page = spec.page ?? (row?.state === "no_phone" ? "phone" : null);
  const said = `${spec.name}, ${row === undefined ? "…" : accessWords(row)}. ${spec.line}`;
  if (page === null) {
    return el("div", { class: "settings-row access-row", role: "listitem", "aria-label": said, dataset: { row: spec.id } }, icon(spec.mark), words, value(row, toCheck));
  }
  return el("a", { class: "settings-row access-row", href: settingsHref(page), "aria-label": said, dataset: { row: spec.id } }, icon(spec.mark), words, value(row, toCheck), icon("chevron"));
}

/** The line under the iPhone's rows: which phone told them and when, or how to have it tell. */
function toldLine(view) {
  const phoneRow = view.rows.find((row) => IPHONE.has(row.id));
  if (phoneRow === undefined || phoneRow.state === "no_phone") {
    return null;
  }
  const words =
    view.phone === null ? t("access.neverTold") : view.phone.stale ? t("access.toldLongAgo", { when: ago(view.phone.at) }) : t("access.told", { when: ago(view.phone.at) });
  return el("p", { class: "access-told" }, words);
}

/** The phone reports its own permissions. The web can display, but not grant or revoke, these permissions. */
export function phoneAppsSection(view) {
  const reported = new Map(view.rows.map((row) => [row.id, row]));
  const specs = GROUPS.flat().filter(({ id }) => IPHONE.has(id));
  return el(
    "section",
    { class: "settings-group", "aria-label": t("views.connectors.phoneApps") },
    el("h2", { class: "section-label" }, t("views.connectors.phoneApps")),
    el("div", { class: "card", role: "list" }, specs.map((spec) => rowOf(spec, reported.get(spec.id), 0))),
    toldLine(view),
  );
}

function paint(root, view) {
  const rows = new Map((view?.rows ?? []).map((row) => [row.id, row]));
  const groups = GROUPS.map((group, at) =>
    el(
      "section",
      { class: "settings-group" },
      el("div", { class: "card", role: "list" }, group.map((spec) => rowOf(spec, view === null ? undefined : rows.get(spec.id), spec.id === "memory" ? (view?.to_check ?? 0) : 0))),
      at === 1 && view !== null ? toldLine(view) : null,
    ),
  );
  root.replaceChildren(el("div", { class: "settings-list access-list" }, ...groups));
}

export function mount(root, ctx) {
  ctx.head.setLead(t("access.lead"));
  const body = el("div", null, loadingPanel());
  root.append(body);
  let gone = false;

  async function load() {
    paint(body, null);
    try {
      const view = await api.get("/access");
      if (!gone) {
        paint(body, view);
      }
    } catch (error) {
      if (!gone) {
        body.replaceChildren(errorPanel(error, () => attempt(load)));
      }
    }
  }
  attempt(load);
  return () => {
    gone = true;
  };
}
