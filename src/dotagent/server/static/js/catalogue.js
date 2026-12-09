// The services Dot works with and where each stands (item 316), for Settings › Connect apps (views/connectors.js), where
// Connect apps leads (item 545): the listings of `GET /plugins`, the applications of `GET /connections` and the MCP
// servers of `GET /mcp/servers`, the first step each service offers and the steps under way. The steps (items 278 and
// 279) are macOS's question for an application of the Mac, and after a no the Automation pane of System Settings;
// OneDrive itself, to sign in; the sign-in page in Dot's browser for an application of the web; an MCP server that Dot
// tries first, and signs in to in this browser on the service's own page when it asks.

import { api } from "./api.js";
import { clip, el, } from "./dom.js";
import { markContent, markTile } from "./marks.js";
import { field } from "./panels.js";
import { attempt, confirmDialog, formDialog } from "./ui.js";
import { t, tCount } from "./i18n.js";

export const STATE_WORDS = {
  allowed: t("catalogue.allowed"),
  not_asked: t("catalogue.notAskedYet"),
  not_open: t("catalogue.notChecked"),
  refused: t("catalogue.refused"),
  not_installed: t("catalogue.notInstalled"),
  signed_in: t("catalogue.signedIn"),
  signed_out: t("catalogue.notSignedIn"),
  lent: t("catalogue.yourChrome"),
  synced: t("catalogue.syncing"),
  not_synced: t("catalogue.notSyncing"),
};
export const CONNECTED_STATES = new Set(["allowed", "signed_in", "synced", "lent"]);
export const STEP_LABELS = { ask: t("catalogue.allow"), settings: t("catalogue.openSystemSettings"), sign_in: t("catalogue.signIn"), open_app: t("catalogue.open") };
export const MCP_STATE_WORDS = { ready: t("catalogue.ready"), left_out: t("catalogue.leftOut"), disabled: t("catalogue.off"), trying: t("catalogue.trying"), signing_in: t("catalogue.waitingForYourSignIn") };
export const MCP_STATE_TONES = { ready: "b-ok", left_out: "b-bad", trying: "b-info", signing_in: "b-warn" };
// What each way is called on a service's page, and on its tile when it is the service's first.
export const WAY_NAMES = { mcp: t("catalogue.connectedApp"), mac: t("catalogue.macApp"), web: t("catalogue.dotSBrowser"), folder: t("catalogue.syncedFolder"), vault: "1Password" };
// Where a service account token for 1Password is made (item 493), at 1password.com.
const VAULT_TOKEN_HELP = "https://start.1password.com/developer-tools/infrastructure-secrets/serviceaccount/";
// While Dot tries a server or waits for a sign-in, the page asks how it stands this often.
const MCP_POLL_MS = 2000;

/** A service's mark on its tile (item 946): its logo, else the interface's icon or the plug, in the tile's ink. */
export function pluginMark(plugin) {
  const mark = el("span", { class: "plugin-mark", "aria-hidden": "true" }, markContent(plugin));
  markTile(mark, plugin);
  return mark;
}

/** How a service of the catalogue connects, in a chip's words (item 408): signed in, with a key, open to all, or
 * started on this Mac. */
function mcpWords(service) {
  if (service === undefined || service === null) {
    return t("catalogue.connectedApp");
  }
  if (service.kind === "local") {
    return service.secrets.length > 0 ? t("catalogue.onThisMacKey") : t("catalogue.onThisMac");
  }
  // A service that signs in with an OAuth client of the owner's (item 2111) asks for it as for a key, then signs in.
  if (service.setup !== null && service.setup !== undefined) {
    return t("catalogue.signIn");
  }
  if (service.secrets.length > 0) {
    return t("catalogue.key");
  }
  return service.signs_in ? t("catalogue.signIn") : t("catalogue.openToAll");
}

/** Where a service of the catalogue stands before it is added, in a badge's words (item 408). */
export function serviceWords(service) {
  if (service === undefined || service === null) {
    return t("catalogue.openToAll");
  }
  if (service.kind === "local") {
    return t("catalogue.onThisMac");
  }
  if (service.setup !== null && service.setup !== undefined) {
    return t("catalogue.signsIn");
  }
  if (service.secrets.length > 0) {
    return t("catalogue.takesAKey");
  }
  return service.signs_in ? t("catalogue.signsIn") : t("catalogue.openToAll");
}

/** The redirect address an OAuth client of the owner's is registered with (item 2111): this page's own callback, where
 * the authorization server sends the browser back, in a field that reads only, to copy into the service's console. */
export function redirectField() {
  const address = el("input", { class: "input mono", type: "text", readonly: "", value: `${location.origin}/oauth/callback`, "aria-label": t("catalogue.redirectAddress") });
  address.addEventListener("focus", () => address.select());
  return field(t("catalogue.redirectAddress"), address, t("catalogue.redirectAddressHint"));
}

/**
 * The dialog that chooses the tools of an MCP server (`offered`, of `GET /mcp/servers/{name}/offered`): a tick for
 * each, those of its allow list ticked, or every one when it has none, and All tools to tick or untick them at once.
 * Resolves to the names chosen, or null when the owner closed it.
 */
function toolsDialog(offered) {
  return new Promise((resolve) => {
    const ticks = [];
    const dialog = el("dialog", { class: "modal import-dialog", "aria-labelledby": "tools-title" });
    const go = el("button", { class: "btn primary", type: "button", onclick: () => dialog.close("ok") });
    const cancel = el("button", { class: "btn", type: "button", onclick: () => dialog.close("cancel") }, t("catalogue.cancel"));
    const count = el("span", { class: "hint" });
    const chosen = new Set(offered.allow.length === 0 ? offered.tools.map((tool) => tool.name) : offered.allow);
    const all = el("input", {
      type: "checkbox",
      onchange: () => {
        for (const tick of ticks) {
          tick.box.checked = all.checked;
        }
        paint();
      },
    });

    function paint() {
      const picked = ticks.filter((tick) => tick.box.checked).length;
      go.textContent = picked === 0 ? t("catalogue.save") : t("catalogue.savePicked", { picked });
      go.disabled = picked === 0;
      count.textContent = t("catalogue.pickedOfLength", { picked, length: ticks.length });
      all.checked = picked === ticks.length;
      all.indeterminate = picked > 0 && picked < ticks.length;
    }

    const rows = offered.tools.map((tool) => {
      const box = el("input", { type: "checkbox", checked: chosen.has(tool.name), onchange: paint });
      ticks.push({ box, name: tool.name });
      return el(
        "label",
        { class: "import-row" },
        box,
        el("span", { class: "import-row-main" }, el("span", { class: "import-row-name mono" }, tool.name), el("span", { class: "import-row-detail" }, clip(tool.description, 140))),
      );
    });
    dialog.append(
      el(
        "div",
        { class: "modal-body" },
        el("h3", { id: "tools-title" }, t("catalogue.chooseTheActionsOfServer", { server: offered.server })),
        el("p", { class: "muted" }, t("catalogue.itOffersPartTheOnes", { part: tCount(offered.tools.length, "catalogue.countAction", "catalogue.countActions") })),
        count,
        el("label", { class: "import-row" }, all, el("span", { class: "import-row-main" }, el("span", { class: "import-row-name" }, t("catalogue.allActions")))),
        el("div", { class: "import-list" }, rows),
      ),
      el("div", { class: "modal-actions" }, cancel, go),
    );
    dialog.addEventListener("close", () => {
      dialog.remove();
      resolve(dialog.returnValue === "ok" ? ticks.filter((one) => one.box.checked).map((one) => one.name) : null);
    });
    paint();
    document.body.append(dialog);
    dialog.showModal();
    go.focus();
  });
}

/**
 * The services and where each stands, read with `load()`: `onChange()` runs whenever what is shown should be drawn
 * again (a step started or ended, the servers changed). While Dot tries a server or waits for a sign-in, it asks again
 * how the servers stand by itself. Returns the state (`plugins`, `listing`, `servers`) and what reads and acts on it; a
 * service's key and 1Password's token are asked for in a dialog each (item 615). `dispose()` stops the asking and lets go
 * of the icons read.
 */
export function createCatalogue(onChange) {
  let disposed = false;
  let plugins = null;
  let listing = null;
  let servers = null;
  // Where the owner's 1Password stands (item 493, `GET /vault`).
  let vault = null;
  let polling = null;
  // The steps under way, by what they act on (`app:<id>`, `mcp:<service or name>`, `server:<name>`): their buttons stay
  // off while the page paints again, and an application's says that macOS asks.
  const busy = new Set();
  function changed() {
    if (!disposed) {
      onChange();
    }
  }

  /** Where `way` stands now: its application of `GET /connections`, or its server and service of `GET /mcp/servers`. */
  function wayNow(way) {
    if (way.kind === "mcp") {
      return {
        server: servers.servers.find((one) => one.service === way.ref) ?? null,
        service: servers.services.find((one) => one.id === way.ref) ?? null,
      };
    }
    if (way.kind === "vault") {
      return { vault };
    }
    return { app: listing.apps.find((one) => one.id === way.ref) ?? null };
  }

  function wayConnected(way) {
    const now = wayNow(way);
    if (way.kind === "mcp") {
      return now.server !== null && now.server.state === "ready";
    }
    if (way.kind === "vault") {
      return vaultReady();
    }
    return now.app !== undefined && now.app !== null && CONNECTED_STATES.has(now.app.state);
  }

  /** Whether 1Password is connected and its vaults were read (item 493). */
  function vaultReady() {
    return vault?.connected === true && vault.error === null && vault.vaults.length > 0;
  }

  function connected(plugin) {
    return plugin.ways.some(wayConnected);
  }

  /** The first step `plugin` offers, by its ways in order: `{ label, take }` for a button, `{ label, link }` for the
   * sign-in page an MCP server waits on, `{ label, working }` while Dot tries its server (Connecting, item 2460), or
   * null when it has none to take. A service's server is added with Connect, and one whose sign-in ran out is signed in
   * to again with Authorize, the words of the phone's sheet (item 2460). A service
   * whose name a server of the config or of a plugin holds already is not added again. A service that takes a key
   * (item 408) asks for it first (`keyed`): its step opens the dialog that takes it (item 615). 1Password's step is its
   * page (`page`, item 493), which offers its two ways to connect. */
  function firstStep(plugin) {
    for (const way of plugin.ways) {
      const now = wayNow(way);
      if (way.kind === "vault") {
        // Its page says what Connect makes and offers a token instead (item 493): the step is that page (`page`).
        if (vault !== null && !vault.connected) {
          return { label: t("catalogue.connect"), key: "vault", keyed: true, page: true, take: async () => undefined };
        }
        continue;
      }
      if (way.kind === "mcp") {
        if (now.server === null) {
          if (now.service?.added) {
            continue;
          }
          const service = now.service;
          if (service !== undefined && service !== null && service.secrets.length > 0) {
            const button = () => document.querySelector(`[data-plugin="${plugin.id}"] .plugin-add`);
            return { label: t("catalogue.connect"), key: `mcp:${way.ref}`, keyed: true, take: () => askSecrets(service, button) };
          }
          return { label: t("catalogue.connect"), key: `mcp:${way.ref}`, keyed: false, take: () => add({ service: way.ref, name: null, address: null, secrets: {} }) };
        }
        if (now.server.state === "signing_in" && now.server.link !== null) {
          return { label: t("catalogue.signIn"), link: now.server.link };
        }
        if (now.server.state === "trying" || now.server.state === "signing_in") {
          return { label: t("catalogue.connecting"), key: `server:${now.server.name}`, keyed: false, working: true, take: async () => undefined };
        }
        if (now.server.state === "left_out" && now.server.origin === "connected") {
          const server = now.server;
          return { label: server.signs_in ? t("catalogue.authorize") : t("catalogue.tryAgain"), key: `server:${server.name}`, keyed: false, take: () => connectAgain(server) };
        }
        continue;
      }
      if (now.app !== undefined && now.app !== null && now.app.step !== null) {
        const app = now.app;
        return { label: STEP_LABELS[app.step], key: `app:${app.id}`, keyed: false, take: () => takeStep(app) };
      }
    }
    return null;
  }

  /** Where `plugin` stands, in a badge: a way that is connected, else the server Dot has for it, else its first way;
   * null for an MCP service Dot has no server of. */
  function standing(plugin) {
    const { ways } = plugin;
    const shown = ways.find(wayConnected) ?? ways.find((way) => way.kind === "mcp" && wayNow(way).server !== null) ?? ways[0];
    if (shown === undefined) {
      return null;
    }
    const now = wayNow(shown);
    if (shown.kind === "vault") {
      return vaultBadge();
    }
    if (shown.kind === "mcp") {
      return now.server === null ? null : el("span", { class: `badge ${MCP_STATE_TONES[now.server.state] ?? "b-muted"}` }, MCP_STATE_WORDS[now.server.state] ?? now.server.state);
    }
    if (now.app === null) {
      return null;
    }
    const tone = CONNECTED_STATES.has(now.app.state) ? "b-ok" : now.app.state === "refused" ? "b-bad" : "b-muted";
    return el("span", { class: `badge ${tone}` }, STATE_WORDS[now.app.state] ?? now.app.state);
  }

  /** Where 1Password stands, in a badge (item 493). */
  function vaultBadge() {
    if (vault === null) {
      return null;
    }
    if (!vault.connected) {
      return el("span", { class: "badge b-muted" }, vault.cli === null ? t("catalogue.notInstalled") : t("catalogue.notConnected"));
    }
    if (vault.error !== null) {
      return el("span", { class: "badge b-bad" }, t("catalogue.cannotRead"));
    }
    const logins = vault.vaults.reduce((sum, one) => sum + one.logins, 0);
    return el("span", { class: "badge b-ok" }, tCount(logins, "catalogue.countLogin", "catalogue.countLogins"));
  }

  /** Ask for a service account token for 1Password, on its page, in a dialog (items 493 and 615): a password field,
   * where to make one, Cancel and Connect. The token goes to the daemon once, which keeps it in its .env; the field is
   * emptied as the dialog closes. Resolves once the dialog is closed. `returnFocus` finds the button the dialog gives
   * the focus back to when the page was drawn again meanwhile. */
  function askVault(returnFocus) {
    const input = el("input", { class: "input mono", type: "password", autocomplete: "off", autocapitalize: "off", spellcheck: "false", "aria-label": t("catalogue.1passwordServiceAccountKey") });
    return formDialog({
      title: t("catalogue.useAServiceAccountKey"),
      description: t("catalogue.aKeyYouMadeAt"),
      body: field(t("catalogue.serviceAccountKey"), input, el("a", { href: VAULT_TOKEN_HELP, target: "_blank", rel: "noopener noreferrer" }, t("catalogue.makeOneThatReadsA"))),
      submitLabel: t("catalogue.connect"),
      size: "narrow",
      returnFocus,
      onSubmit: () => pasteVaultToken(input.value.trim()),
    }).closed;
  }

  /** Connect 1Password with the owner's op, through the 1Password app, which asks them first (item 493). */
  function connectVault() {
    return busyWith("vault", async () => {
      const now = await api.post("/vault/connect", {});
      if (!disposed) {
        vault = now;
      }
    });
  }

  function pasteVaultToken(token) {
    return busyWith("vault", async () => {
      const now = await api.post("/vault/token", { token });
      if (!disposed) {
        vault = now;
      }
    });
  }

  async function disconnectVault() {
    const sure = await confirmDialog({
      title: t("catalogue.disconnect1passwordFromDot"),
      message: t("catalogue.tasksFillInNoLogin"),
      confirmLabel: t("catalogue.disconnect"),
      focusCancel: true,
    });
    if (!sure) {
      return;
    }
    await busyWith("vault", async () => {
      const now = await api.del("/vault");
      if (!disposed) {
        vault = now;
      }
    });
  }

  /** How `plugin` connects, in a chip: its first way, an MCP server's sign-in with it. */
  function howChip(plugin) {
    const [first] = plugin.ways;
    if (first.kind === "mcp") {
      const service = servers.services.find((one) => one.id === first.ref);
      return el("span", { class: "chip" }, mcpWords(service));
    }
    return el("span", { class: "chip" }, WAY_NAMES[first.kind]);
  }

  /**
   * Ask for the secrets of a service that takes them (item 408), in a dialog (item 615): a password field for each,
   * where to get one, Cancel and Add. The values go to the daemon once, which keeps them in its .env; the fields are
   * emptied as the dialog closes, so a key typed and then cancelled is gone when the dialog opens again (item 559).
   * Resolves once the dialog is closed. `returnFocus` finds the button the dialog gives the focus back to when the page
   * was drawn again meanwhile. A service that signs in with an OAuth client of the owner's (item 2111) says how to make
   * one (`setup`) and shows the redirect address to register with it: this page's own, where the sign-in comes back.
   */
  function askSecrets(service, returnFocus) {
    const inputs = service.secrets.map((secret) => [
      secret,
      el("input", { class: "input mono", type: "password", autocomplete: "off", autocapitalize: "off", spellcheck: "false", "aria-label": `${service.name}: ${secret.label}` }),
    ]);
    const fields = inputs.map(([secret, input]) =>
      field(secret.label, input, secret.help === null ? "" : el("a", { href: secret.help, target: "_blank", rel: "noopener noreferrer" }, t("catalogue.whereToGetOne"))),
    );
    const setup = service.setup;
    const ownClient = service.signs_in && setup !== null && setup !== undefined;
    const instructions = setup ? [el("p", { class: "hint catalogue-setup" }, setup)] : [];
    return formDialog({
      title: t("catalogue.addName", { name: service.name }),
      description: ownClient ? t("catalogue.ownClientIntro") : t("catalogue.dotTriesTheConnectionBefore"),
      body: [...instructions, ...(ownClient ? [redirectField()] : []), ...fields],
      submitLabel: t("catalogue.add"),
      size: "narrow",
      returnFocus,
      onSubmit: () => add({ service: service.id, name: null, address: null, secrets: Object.fromEntries(inputs.map(([secret, input]) => [secret.name, input.value])) }),
    }).closed;
  }

  /** Switch GitHub's server (item 2113) to its read tools alone, or back to all of them; the page shows the server the
   * daemon answers with. */
  function setReadOnly(server, on) {
    return busyWith(`server:${server.name}`, async () => {
      await api.put(`/mcp/servers/${encodeURIComponent(server.name)}/read-only`, { on });
      await refreshServers();
    });
  }

  /** Do `work` with `key` busy: what is shown is drawn again as it starts and once it is done. */
  async function busyWith(key, work) {
    busy.add(key);
    changed();
    try {
      await work();
    } finally {
      busy.delete(key);
      changed();
    }
  }

  function takeStep(app) {
    return busyWith(`app:${app.id}`, async () => {
      const now = await api.post(`/connections/${encodeURIComponent(app.id)}`, {});
      if (!disposed) {
        listing = { ...listing, apps: listing.apps.map((one) => (one.id === now.id ? now : one)) };
      }
    });
  }

  function add(body) {
    return busyWith(`mcp:${body.service ?? body.name}`, async () => {
      await api.post("/mcp/servers", { ...body, origin: location.origin });
      await refreshServers();
    });
  }

  function connectAgain(server) {
    return busyWith(`server:${server.name}`, async () => {
      await api.post(`/mcp/servers/${encodeURIComponent(server.name)}/connect`, { origin: location.origin });
      await refreshServers();
    });
  }

  /** Switch `server`, one that comes with Dot (item 583), on or off: on starts it and its tools go to the runs that
   * start after, off stops it; the config file keeps the switch. The page shows the listing the daemon answers with. */
  function switchServer(server, on) {
    return busyWith(`server:${server.name}`, async () => {
      const now = await api.put(`/mcp/servers/${encodeURIComponent(server.name)}/switch`, { on });
      if (!disposed) {
        servers = now;
      }
    });
  }

  /** Choose the tools of `server`: they become its allow list (none with every one chosen), and Dot connects it again
   * with them. */
  async function chooseTools(server) {
    const path = `/mcp/servers/${encodeURIComponent(server.name)}`;
    let offered = null;
    await busyWith(`server:${server.name}`, async () => {
      offered = await api.get(`${path}/offered`);
    });
    const tools = disposed || offered === null ? null : await toolsDialog(offered);
    if (tools === null) {
      return;
    }
    await busyWith(`server:${server.name}`, async () => {
      await api.put(`${path}/allow`, { tools });
      await refreshServers();
    });
  }

  async function remove(server, service) {
    // One added from another agent of this Mac is taken back from Dot alone (item 497): the agent keeps it.
    const sure = await confirmDialog({
      title: t("catalogue.removeValueFromDot", { value: service ? service.name : server.name }),
      message:
        server.origin === "elsewhere"
          ? t("catalogue.dotStopsItNowAnd")
          : t("catalogue.itsActionsLeaveTheTasks"),
      confirmLabel: t("catalogue.remove"),
      focusCancel: true,
    });
    if (!sure) {
      return;
    }
    await busyWith(`server:${server.name}`, async () => {
      const now = await api.del(`/mcp/servers/${encodeURIComponent(server.name)}`);
      if (!disposed) {
        servers = now;
      }
    });
  }

  /** Take the plugin `server` comes with out of Dot (item 497): its servers stop now, its skills leave the runs that
   * start after, and its folder goes to the Trash. */
  async function removePlugin(server) {
    const sure = await confirmDialog({
      title: t("catalogue.removeThePluginPluginFrom", { plugin: server.plugin }),
      message: t("catalogue.itsConnectedAppsStopNow"),
      confirmLabel: t("catalogue.remove"),
      focusCancel: true,
    });
    if (!sure) {
      return;
    }
    await busyWith(`server:${server.name}`, async () => {
      const now = await api.del(`/installed-plugins/${encodeURIComponent(server.plugin)}`);
      if (!disposed) {
        servers = now;
      }
    });
  }

  /** Ask again how the MCP servers stand, and keep asking while Dot tries one or waits for a sign-in. What is shown is
   * drawn again only when they changed, so that a field being typed in, a tap and a step under way survive the asking. */
  async function refreshServers() {
    const found = await api.get("/mcp/servers");
    if (disposed) {
      return;
    }
    if (JSON.stringify(found) !== JSON.stringify(servers)) {
      servers = found;
      changed();
    }
    keepPolling();
  }

  function keepPolling() {
    clearTimeout(polling);
    polling = null;
    if (!disposed && servers !== null && servers.servers.some((server) => server.state === "trying" || server.state === "signing_in")) {
      polling = setTimeout(() => attempt(refreshServers), MCP_POLL_MS);
    }
  }

  /** Read the services, the applications, the servers and 1Password; it throws when the daemon could not be asked. */
  async function load() {
    const found = await Promise.all([api.get("/plugins"), api.get("/connections"), api.get("/mcp/servers"), api.get("/vault")]);
    if (disposed) {
      return;
    }
    [{ plugins }, listing, servers, vault] = found;
    changed();
    keepPolling();
  }

  return {
    get plugins() {
      return plugins;
    },
    get listing() {
      return listing;
    },
    get servers() {
      return servers;
    },
    get vault() {
      return vault;
    },
    /** Whether the step that acts on `key` is under way. */
    busy: (key) => busy.has(key),
    wayNow,
    connected,
    firstStep,
    standing,
    howChip,
    askSecrets,
    askVault,
    vaultBadge,
    connectVault,
    disconnectVault,
    takeStep,
    add,
    connectAgain,
    switchServer,
    setReadOnly,
    chooseTools,
    remove,
    removePlugin,
    load,
    dispose() {
      disposed = true;
      clearTimeout(polling);
    },
  };
}
