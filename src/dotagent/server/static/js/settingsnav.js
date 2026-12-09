// The sidebar while the settings are open (item 562): a search of the settings (`/` takes the focus, item 1336), the
// settings' groups of rows (item 999, as the phone's sheet, after seven sections of tabs, item 845), a row one page with a
// small mark, with what some hold (the notes about you that wait for a look on Access, how many schedules are on), and
// Back to chats at the foot. The pages Access holds (item 2649) are rows only while the search matches them. sidebar.js
// shows it in the place of the chats and its pages (a Mac's window; a phone has the list of tabs for a page of its own,
// views/settings.js). The daemon's state is the page's (shell.js): the connection, and the emergency stop's banner.

import { api, query } from "./api.js";
import { el, setText } from "./dom.js";
import { icon } from "./icons.js";
import { LAST_CHAT_KEY, readPref } from "./prefs.js";
import { developerMode, onDeveloperMode } from "./developer.js";
import { ACCESS_ROWS, listedAs, listsTab, matchesSearch, memoryValueNodes, SETTINGS_GROUPS, settingsHref, tabAt, tabOf } from "./settingstabs.js";
import { t } from "./i18n.js";

// The rows whose count or state the nav shows at their right (readValues); the main model's name, which ran long beside
// Models, it shows no more (item 852), and the theme is the phone's sheet's alone.
const NAV_VALUES = new Set(["access", "schedules"]);

/**
 * Build the nav. `homeHref` is where Back to chats leads when no chat was open before. `onNavigate` runs after a link is
 * followed (the drawer closes), `onCollapse` hides the sidebar. Returns the element, `setRoute()` (the address is read
 * again), `focusClose()` and `dispose()`.
 */
export function buildSettingsNav({ homeHref, onNavigate, onCollapse }) {
  const hide = el("button", { class: "icon-btn", type: "button", title: t("settingsnav.hideSidebar"), "aria-label": t("settingsnav.hideSidebar"), onclick: onCollapse }, icon("panelLeft"));
  const back = el("a", { class: "settings-back", href: homeHref, onclick: onNavigate }, icon("arrowLeft"), el("span", null, t("settingsnav.backToChats")));
  const values = new Map([...NAV_VALUES].map((id) => [id, el("span", { class: "snav-value" })]));
  // A row of the page it names, by its id (the open one is marked): its small mark and its name. A page Access holds
  // (item 2649) has a row under Access's that shows only while the search matches it (`searched`).
  const links = new Map();
  const entries = [];
  function linkOf(row, searched) {
    const tab = tabOf(row.tab);
    const link = el(
      "a",
      { class: "snav-link", href: settingsHref(tab.id), onclick: onNavigate, hidden: searched },
      icon(tab.icon),
      el("span", { class: "snav-label" }, tab.label),
      row.value === undefined ? null : (values.get(row.value) ?? null),
    );
    links.set(tab.id, link);
    entries.push({ tab, line: row.line, link, searched });
    return link;
  }
  const groups = SETTINGS_GROUPS.map((group) => {
    const rows = group.rows.flatMap((row) => (row.tab === "access" ? [linkOf(row, false), ...ACCESS_ROWS.map((held) => linkOf(held, true))] : [linkOf(row, false)]));
    const section = el("section", { class: "snav-group", "aria-label": group.title ?? null }, group.title === null ? null : el("h3", { class: "snav-group-title" }, group.title), rows);
    return { section, rows };
  });
  const search = el("input", {
    class: "snav-input",
    type: "search",
    autocomplete: "off",
    spellcheck: "false",
    placeholder: t("settingsnav.search"),
    "aria-label": t("settingsnav.searchSettings"),
  });
  const empty = el("p", { class: "snav-empty", hidden: true }, t("settingsnav.noSettingMatches"));
  const element = el(
    "nav",
    { class: "settings-nav", "aria-label": t("settingsnav.settings") },
    el("div", { class: "settings-nav-top", "data-tauri-drag-region": "" }, hide),
    el("label", { class: "snav-search" }, icon("search"), search, el("kbd", { class: "snav-key", "aria-hidden": "true" }, "/")),
    el("div", { class: "snav-groups" }, groups.map((group) => group.section), empty),
    el("div", { class: "settings-nav-foot" }, back),
  );

  /** Show the rows that match `search` (all of them when it is empty) and the groups that still hold one; a page only
   * developer mode lists (item 3020) shows only while it is on. */
  function filter() {
    const typed = search.value.trim();
    const developer = developerMode();
    let shown = 0;
    for (const entry of entries) {
      const match = listsTab(entry.tab.id, developer) && (typed === "" ? !entry.searched : matchesSearch(entry.tab, entry.line, typed));
      entry.link.hidden = !match;
      shown += match ? 1 : 0;
    }
    for (const group of groups) {
      group.section.hidden = group.rows.every((link) => link.hidden);
    }
    empty.hidden = shown !== 0;
  }
  search.addEventListener("input", filter);
  filter();
  // Developer mode switched in Settings › General (item 3020) lists or leaves out its pages at once.
  const stopDeveloper = onDeveloperMode(() => filter());
  search.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && search.value !== "") {
      event.preventDefault();
      search.value = "";
      filter();
    } else if (event.key === "Enter") {
      const first = entries.find((entry) => !entry.link.hidden);
      if (first !== undefined) {
        event.preventDefault();
        location.hash = first.link.getAttribute("href");
        search.value = "";
        filter();
        search.blur();
        onNavigate?.();
      }
    }
  });
  // `/` takes the focus while the settings are open and no box has it.
  function onSlash(event) {
    const typing = event.target instanceof Element && event.target.closest("input, textarea, select, [contenteditable]") !== null;
    if (event.key !== "/" || typing || event.metaKey || event.ctrlKey || event.altKey || element.closest("#sidebar")?.dataset.mode !== "settings") {
      return;
    }
    event.preventDefault();
    search.focus();
    search.select();
  }
  document.addEventListener("keydown", onSlash);
  // A note about you said to be right, corrected or forgotten on the Memory page (item 2297): its row's count reads again.
  const onMemoryCounts = () => readValues();
  window.addEventListener("dot:memory-counts", onMemoryCounts);

  let disposed = false;

  // The open page's row is marked: Access's for a page Access holds (item 2649).
  function paintCurrent() {
    const at = tabAt(location.hash);
    const current = at === null ? null : listedAs(at);
    for (const [id, link] of links) {
      if (id === current) {
        link.setAttribute("aria-current", "page");
      } else {
        link.removeAttribute("aria-current");
      }
    }
  }

  /** What the tabs hold, read from the daemon each time the nav is shown or the tab changes; one that cannot be read leaves its place empty. */
  async function readValues() {
    const [notes, schedules] = await Promise.allSettled([api.get(`/memories${query({ limit: 1, offset: 0 })}`), api.get("/schedules")]);
    if (disposed) {
      return;
    }
    // Access shows the badge of the notes about you that wait for a look (item 2297), which Memory's row showed until
    // Memory stood under Access (item 2649).
    if (notes.status === "fulfilled") {
      values.get("access").replaceChildren(...memoryValueNodes(notes.value, ""));
    }
    if (schedules.status === "fulfilled") {
      const on = schedules.value.filter((view) => view.record.enabled).length;
      setText(values.get("schedules"), on === 0 ? "" : String(on));
    }
  }

  paintCurrent();

  return {
    element,
    /** The address changed (or the settings were opened): mark the open tab, point Back at the chat last open and read the tabs' values. */
    setRoute() {
      paintCurrent();
      const last = readPref(LAST_CHAT_KEY);
      back.href = last?.startsWith("/runs") ? `#${last}` : homeHref;
      readValues();
    },
    focusClose() {
      hide.focus();
    },
    dispose() {
      disposed = true;
      document.removeEventListener("keydown", onSlash);
      window.removeEventListener("dot:memory-counts", onMemoryCounts);
      stopDeveloper();
    },
  };
}
