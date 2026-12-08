// The action card of show_cards (kind "action", item 2941): a step only the owner can take in Dot's own screens, as one
// compact card, the app's icon, its name, a line of what it is for and ONE button. The run names only the action
// (connect_connector, choose_scope, open_setting) and the app or setting by its id; the name, line, icon and button come
// from Dot's own lists (`GET /plugins`, the settings pages), and the button runs the Connectors page's own step, never
// an address the run wrote. The state is read where the card is shown, so it says "Connected" once the owner has
// connected the app, and still says so when the chat is opened again; a second card is the next step.

import { createCatalogue, pluginMark } from "./catalogue.js";
import { el } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { ACCESS_ROWS, SETTINGS_GROUPS, TABS } from "./settingstabs.js";

/** @typedef {{kind: "action", action: "connect_connector" | "choose_scope" | "open_setting", target: string}} Action */

/** The card's state, drawn again: every card of the page paints from one catalogue of the apps, which reads them once
 * and again as the owner comes back to the page (the sign-in is on another page) and while Dot tries a server. */
let shared = /** @type {ReturnType<typeof createCatalogue> | null} */ (null);
const painters = /** @type {Set<() => void>} */ (new Set());

function reading() {
  if (shared === null) {
    shared = createCatalogue(() => {
      for (const paint of painters) {
        paint();
      }
    });
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible" && painters.size > 0) {
        shared?.load().catch(() => undefined);
      }
    });
    shared.load().catch(() => undefined);
  }
  return shared;
}

/** The one line a setting's page has in the settings' own list. */
function settingLine(id) {
  const rows = [...SETTINGS_GROUPS.flatMap((group) => group.rows), ...ACCESS_ROWS];
  return rows.find((row) => row.tab === id)?.line ?? "";
}

/** @param {string} label @param {string} href */
function linkButton(label, href) {
  return el("a", { class: "btn sm primary", href }, label);
}

/** @param {string} label @param {() => unknown} take @param {boolean} [working] */
function pressButton(label, take, working = false) {
  return el("button", { class: "btn sm primary", type: "button", disabled: working, "aria-busy": working ? "true" : null, onclick: take }, label);
}

/** The card's one button, or its state once nothing is left to press. @param {Action} card @param {*} plugin */
function connectorButton(card, plugin, catalogue) {
  if (catalogue.connected(plugin)) {
    if (card.action === "connect_connector") {
      return el("span", { class: "badge b-ok" }, t("cards.connected"));
    }
    const server = catalogue.servers.servers.find((one) => plugin.ways.some((way) => way.kind === "mcp" && way.ref === one.service) && one.origin === "connected");
    return server === undefined
      ? linkButton(t("cards.choose"), `#/settings/connectors/${encodeURIComponent(plugin.id)}`)
      : pressButton(t("cards.choose"), () => catalogue.chooseTools(server));
  }
  const step = catalogue.firstStep(plugin);
  if (step === null) {
    return catalogue.standing(plugin) ?? "";
  }
  if (step.page === true) {
    return linkButton(step.label, `#/settings/connectors/${encodeURIComponent(plugin.id)}`);
  }
  if (step.link !== undefined) {
    return el("a", { class: "btn sm primary", href: step.link, target: "_blank", rel: "noopener noreferrer" }, icon("external"), step.label);
  }
  const working = step.working === true || catalogue.busy(step.key);
  return pressButton(working ? t("catalogue.connecting") : step.label, step.take, working);
}

/** What the card shows of its app or setting: the mark, the name and the line, and the button. */
function content(card, catalogue) {
  if (card.action === "open_setting") {
    const tab = TABS.find((one) => one.id === card.target);
    if (tab === undefined) {
      return null;
    }
    return { mark: el("span", { class: "plugin-mark", "aria-hidden": "true" }, icon(tab.icon)), name: tab.label, line: settingLine(tab.id), control: linkButton(t("cards.open"), `#/settings/${tab.id}`) };
  }
  const plugin = catalogue.plugins?.find((one) => one.id === card.target);
  if (plugin === undefined) {
    return null;
  }
  return { mark: pluginMark(plugin), name: plugin.name, line: plugin.does, control: connectorButton(card, plugin, catalogue) };
}

/** The card of `card`, drawn again whenever the apps' state changes while it stands on the page. @param {Action} card */
export function actionCard(card) {
  const node = el("section", { class: "chat-card action-card", "data-action": card.action, "data-target": card.target });
  let seen = false;
  function paint() {
    if (node.isConnected) {
      seen = true;
    } else if (seen) {
      painters.delete(paint);
      return;
    }
    const catalogue = reading();
    const shown = card.action !== "open_setting" && catalogue.plugins === null ? null : content(card, catalogue);
    node.replaceChildren(
      ...(shown === null
        ? [el("div", { class: "action-card-text" }, el("h3", null, card.target))]
        : [shown.mark, el("div", { class: "action-card-text" }, el("h3", null, shown.name), el("p", null, shown.line)), el("div", { class: "action-card-control" }, shown.control)]),
    );
  }
  painters.add(paint);
  paint();
  return node;
}
