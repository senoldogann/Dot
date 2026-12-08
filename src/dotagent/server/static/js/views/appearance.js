// Settings › Appearance (item 126): the colour scheme as three miniatures of Dot's window, each
// drawn on the tokens of the scheme it names (System split down the middle), and the themes as a gallery of cards with
// a light and a dark orb each, the card taking the theme for both schemes and an orb for its own; then the interface,
// the motion and the type (item 127), the density, the layout and the faces among them, which General held before.
// Themes of one's own (item 128) are made, copied, changed, exported, deleted and added from a file here; while one is
// being made the Themes card holds its editor and the other cards step aside.

import { facesMove, setFacesMove } from "../actors.js";
import { orb } from "../appearance/orbs.js";
import {
  copiedRoles,
  deleteOwnTheme,
  exportedText,
  freeId,
  idFromName,
  importedFile,
  saveOwnTheme,
  themeFolder,
} from "../appearance/own.js";
import {
  ANSWER_FONT,
  ANSWER_SIZE,
  ANSWER_WEIGHT,
  CHAT_WIDTH,
  CODE_FONT,
  CODE_SIZE,
  CODE_WEIGHT,
  COMPOSER_FONT,
  COMPOSER_SIZE,
  COMPOSER_WEIGHT,
  CONTRAST,
  DETAILS_FONT,
  DETAILS_SIZE,
  DOT_MESSAGES,
  INTERFACE_FONT,
  INTERFACE_SIZE,
  INTERFACE_WEIGHT,
  PANEL_MOTION,
  SIDEBAR_FONT,
  SIDEBAR_SIZE,
  SMOOTHING,
  WEIGHTS,
  WRAP_CODE,
  accepts,
  setValue,
  settingValue,
} from "../appearance/settings.js";
import { APP_ICONS, appIconFile, chooseAppIcon, currentAppIcon, onAppIconChange } from "../appicon.js";
import { el } from "../dom.js";
import { icon } from "../icons.js";
import {
  chooseDensity,
  chooseWork,
  currentDensity,
  currentWork,
  DENSITIES,
  followTheme,
  foldSteps,
  hasOwnLayout,
  setFoldSteps,
  setShowInspector,
  showInspector,
  WORK_SHOWN,
} from "../layout.js";
import { choiceSetting, rangeSetting, switchSetting } from "../panels.js";
import {
  SCHEMES,
  allThemes,
  chooseScheme,
  chooseTheme,
  chooseThemeFor,
  currentScheme,
  findTheme,
  onSchemeChange,
  onThemeChange,
  onThemesChange,
  themePicks,
} from "../theme.js";
import { attempt, confirmDialog, toast } from "../ui.js";
import { themeEditor } from "./themeEditor.js";
import { t } from "../i18n.js";

const REDUCED_MOTION = window.matchMedia("(prefers-reduced-motion: reduce)");
const NAME_UNITS = 48;
// A file larger than this is no theme, whatever it holds (a VS Code theme with its token colours runs to tens of KB).
const MOST_FILE_BYTES = 2 * 1024 * 1024;

function section(title, body) {
  const head = el("div", { class: "card-head" }, el("span", { class: "grow" }, title));
  return el("section", { class: "card" }, head, body);
}

// Dot's window in one scheme, drawn small: the sidebar with its search and three rows, the owner's message and two
// lines of an answer, the composer and its send button, each on the token the window draws it with.
function pane(scheme) {
  return el(
    "span",
    { class: "wire-pane", "data-pane": scheme },
    el(
      "span",
      { class: "wire-side" },
      el("span", { class: "wire-search" }),
      ...[1, 2, 3].map(() => el("span", { class: "wire-row" })),
    ),
    el("span", { class: "wire-bubble" }),
    el("span", { class: "wire-line" }),
    el("span", { class: "wire-line" }),
    el("span", { class: "wire-composer" }, el("span", { class: "wire-send" })),
  );
}

/** The three cards of the colour scheme; the one chosen is pressed. */
function schemeCards() {
  const buttons = new Map();
  for (const scheme of SCHEMES) {
    const panes = scheme.id === "system" ? [pane("light"), pane("dark")] : [pane(scheme.id)];
    const button = el(
      "button",
      { class: "scheme-card", type: "button", title: scheme.hint, onclick: () => chooseScheme(scheme.id) },
      el("span", { class: "wire", "data-wire": scheme.id, "aria-hidden": "true" }, ...panes),
      el("span", { class: "scheme-card-label" }, scheme.label),
    );
    buttons.set(scheme.id, button);
  }
  function paint() {
    for (const [id, button] of buttons) {
      button.setAttribute("aria-pressed", String(id === currentScheme()));
    }
  }
  paint();
  const group = { class: "scheme-cards", role: "group", "aria-label": t("views.appearance.colourScheme") };
  const element = el("div", group, ...buttons.values());
  return { element, dispose: onSchemeChange(paint) };
}

// The names of the app icons (item 2970), by their ids in appicon.js.
const APP_ICON_NAMES = { minimal: t("views.appearance.appIconMinimal"), plush: t("views.appearance.appIconPlush") };

/** The app icon of this browser (item 2970): a card for each, its picture over its name; the one chosen is pressed. */
function appIconCards() {
  const buttons = new Map();
  for (const { id } of APP_ICONS) {
    const button = el(
      "button",
      { class: "scheme-card app-icon-card", type: "button", onclick: () => chooseAppIcon(id), dataset: { appIcon: id } },
      el("img", { class: "app-icon-picture", src: appIconFile(id, "touch-icon-120.png"), alt: "", width: "60", height: "60" }),
      el("span", { class: "scheme-card-label" }, APP_ICON_NAMES[id]),
    );
    buttons.set(id, button);
  }
  function paint() {
    for (const [id, button] of buttons) {
      button.setAttribute("aria-pressed", String(id === currentAppIcon()));
    }
  }
  paint();
  const element = el(
    "div",
    { class: "card-pad stack" },
    el("div", { class: "app-icon-cards", role: "group", "aria-label": t("views.appearance.appIcon") }, ...buttons.values()),
    el("div", { class: "hint" }, t("views.appearance.appIconHint")),
  );
  return { element, dispose: onAppIconChange(paint) };
}

// Take a theme for every scheme it has: both, or the one it was made for.
function pick(theme) {
  if (theme.schemes.length === 2) {
    chooseTheme(theme.id);
  } else {
    chooseThemeFor(theme.schemes[0], theme.id);
  }
}

/**
 * A theme's card: a button over the whole card for every scheme the theme has, an orb for each scheme on its own, and
 * the card's own buttons (`handlers`: duplicate for every theme, edit, export and remove for one's own).
 */
function themeCard(theme, handlers) {
  const orbButton = (scheme) =>
    el(
      "button",
      {
        class: "theme-orb",
        type: "button",
        "data-orb": scheme,
        "aria-label": t("views.appearance.useLabelForScheme", { label: theme.label, scheme }),
        title: t("views.appearance.useForSchemeOnly", { scheme }),
        onclick: () => chooseThemeFor(scheme, theme.id),
      },
      orb(theme.orb(scheme), scheme),
      el("span", { class: "theme-orb-badge", "aria-hidden": "true" }, icon(scheme === "light" ? "sun" : "moon")),
    );
  const orbs = new Map(theme.schemes.map((scheme) => [scheme, orbButton(scheme)]));
  const whole = theme.schemes.length === 2 ? t("views.appearance.lightAndDark") : theme.schemes[0];
  const both = el("button", {
    class: "theme-card-pick",
    type: "button",
    "aria-label": t("views.appearance.useLabelForWhole", { label: theme.label, whole }),
    title: theme.hint,
    onclick: () => pick(theme),
  });
  const action = (name, label, run) =>
    el(
      "button",
      {
        class: "btn ghost sm icon-only",
        type: "button",
        title: label,
        "aria-label": `${label} ${theme.label}`,
        "data-action": name,
        onclick: () => attempt(run),
      },
      icon(name),
    );
  const element = el(
    "div",
    { class: "theme-card", "data-theme-card": theme.id, "data-own": theme.own ? "" : null },
    both,
    el("div", { class: "theme-orbs" }, ...orbs.values()),
    el("div", { class: "theme-card-name" }, theme.label),
    el(
      "div",
      { class: "theme-card-actions" },
      action("copy", t("views.appearance.duplicate"), () => handlers.duplicate(theme)),
      theme.own ? action("pencil", t("views.appearance.edit"), () => handlers.edit(theme)) : null,
      theme.own ? action("download", t("views.appearance.export"), () => handlers.exportTheme(theme)) : null,
      theme.own ? action("trash", t("views.appearance.delete"), () => handlers.remove(theme)) : null,
    ),
  );
  function paint(picks) {
    for (const [scheme, button] of orbs) {
      button.setAttribute("aria-pressed", String(picks[scheme] === theme.id));
    }
    both.setAttribute("aria-pressed", String(theme.schemes.every((scheme) => picks[scheme] === theme.id)));
    element.toggleAttribute("data-in-use", picks.light === theme.id || picks.dark === theme.id);
  }
  return { element, paint };
}

// How far a mouse drags the strip before a press counts as a drag and not a click on a card.
const DRAG_SLOP = 5;

/**
 * The themes on one line (item 126): a strip that scrolls sideways by swipe, trackpad, a mouse's wheel or drag and the
 * arrow keys, each card snapping to the strip's start. When the strip is drawn the card in use stands second, the card
 * before it in sight, as on the phone (item 2325); the first card stays where it is.
 */
function themeStrip(cards) {
  const strip = el("div", { class: "theme-gallery", role: "group", "aria-label": t("views.appearance.themes") }, ...cards.map((card) => card.element));
  // A mouse drags the strip; a touch and a trackpad scroll it natively.
  let drag = null;
  strip.addEventListener("pointerdown", (event) => {
    if (event.pointerType === "mouse" && event.button === 0) {
      drag = { x: event.clientX, left: strip.scrollLeft, moved: false };
    }
  });
  strip.addEventListener("pointermove", (event) => {
    if (drag === null) {
      return;
    }
    const delta = event.clientX - drag.x;
    if (!drag.moved && Math.abs(delta) > DRAG_SLOP) {
      drag.moved = true;
      strip.setPointerCapture(event.pointerId);
      strip.toggleAttribute("data-dragging", true);
    }
    if (drag.moved) {
      strip.scrollLeft = drag.left - delta;
    }
  });
  const release = () => {
    if (drag?.moved) {
      // The click that ends a drag picks nothing.
      strip.addEventListener("click", (event) => event.stopPropagation(), { capture: true, once: true });
      setTimeout(() => strip.removeAttribute("data-dragging"), 0);
    }
    drag = null;
  };
  strip.addEventListener("pointerup", release);
  strip.addEventListener("pointercancel", release);
  // A mouse's wheel scrolls the strip sideways with Shift held; without it the page scrolls on, and a trackpad's
  // sideways swipe scrolls the strip natively.
  strip.addEventListener(
    "wheel",
    (event) => {
      if (event.shiftKey && event.deltaX === 0 && event.deltaY !== 0 && strip.scrollWidth > strip.clientWidth) {
        strip.scrollLeft += event.deltaY;
        event.preventDefault();
      }
    },
    { passive: false },
  );
  // The arrow keys move from card to card.
  strip.addEventListener("keydown", (event) => {
    const step = { ArrowLeft: -1, ArrowRight: 1, Home: -Infinity, End: Infinity }[event.key];
    const picks = [...strip.querySelectorAll(".theme-card-pick")];
    const at = picks.indexOf(document.activeElement);
    if (step === undefined || at === -1) {
      return;
    }
    event.preventDefault();
    const next = picks[Math.min(picks.length - 1, Math.max(0, at + step))];
    next.focus({ preventScroll: true });
    next.closest(".theme-card").scrollIntoView({ block: "nearest", inline: "nearest", behavior: REDUCED_MOTION.matches ? "instant" : "smooth" });
  });
  requestAnimationFrame(() => {
    const inUse = strip.querySelector(".theme-card[data-in-use]");
    if (inUse !== null) {
      showFrom(strip, inUse.previousElementSibling ?? inUse);
    }
  });
  return strip;
}

// Scroll `strip` sideways, at once and without moving the page, so that `card` stands at its start.
function showFrom(strip, card) {
  const start = Number.parseFloat(getComputedStyle(strip).scrollPaddingInlineStart) || 0;
  strip.scrollTo({ left: card.offsetLeft - start, behavior: "instant" });
}

// Hand a theme's file to the browser to download as `<id>.json`.
function download(theme) {
  const url = URL.createObjectURL(new Blob([exportedText(theme)], { type: "application/json" }));
  const link = el("a", { href: url, download: `${theme.id}.json`, hidden: true });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// The editor's start from the theme of each scheme (`sources`, a theme or null): its palette copied, and the action
// colour set by hand, none for a palette the generator made alone, else the palette's own, so that a new background
// or accent keeps it.
function startingPoint(sources) {
  const palettes = { light: null, dark: null };
  const actions = { light: null, dark: null };
  const tuned = { light: false, dark: false };
  for (const scheme of ["light", "dark"]) {
    const theme = sources[scheme];
    if (theme !== null) {
      const generated = theme.own && theme.file.managed === true;
      palettes[scheme] = copiedRoles(theme, scheme);
      actions[scheme] = generated ? null : palettes[scheme].messageAction;
      tuned[scheme] = !generated;
    }
  }
  return { palettes, actions, tuned };
}

// The start of a copy of `theme`: its palettes, for the schemes it has.
function copyOf(theme) {
  const has = (scheme) => (theme.schemes.includes(scheme) ? theme : null);
  return startingPoint({ light: has("light"), dark: has("dark") });
}

/**
 * The themes: the gallery of Dot's and one's own, and the making of one's own. `onEditing(editing)` is told when the
 * editor opens and closes, so that the other cards step aside while a theme is drawn on the page.
 */
function themesCard(onEditing) {
  const title = el("span", { class: "grow" }, t("views.appearance.themes"));
  const create = el(
    "button",
    { class: "btn sm", type: "button", "data-action": "create", title: t("views.appearance.createTheme"), "aria-label": t("views.appearance.createTheme") },
    icon("plus"),
    el("span", { class: "label" }, t("views.appearance.createTheme")),
  );
  const add = el(
    "button",
    { class: "btn sm", type: "button", "data-action": "add", title: t("views.appearance.addTheme"), "aria-label": t("views.appearance.addTheme") },
    icon("upload"),
    el("span", { class: "label" }, t("views.appearance.addTheme")),
  );
  const chooser = el("input", { type: "file", accept: ".json,application/json", hidden: true, "aria-label": t("views.appearance.themeFile") });
  const body = el("div", { class: "card-pad stack" });
  const element = el(
    "section",
    { class: "card", "data-card": "themes" },
    el("div", { class: "card-head" }, title, create, add, chooser),
    body,
  );
  let cards = [];
  let editor = null;

  function paintPicks(picks) {
    for (const card of cards) {
      card.paint(picks);
    }
  }

  function showGallery() {
    cards = allThemes().map((theme) => themeCard(theme, { duplicate, edit, exportTheme: download, remove }));
    const { path, skipped } = themeFolder();
    // replaceChildren() writes a null as the word; el() leaves it out.
    body.replaceChildren(
      el(
        "div",
        { class: "hint" },
        t("views.appearance.aCardTakesItsTheme"),
      ),
      themeStrip(cards),
      el(
        "div",
        { class: "hint", "data-theme-folder": "" },
        t("views.appearance.themesOfYourOwnAre"),
        el("code", { class: "mono theme-folder-path" }, path),
        t("views.appearance.forEveryBrowserAndThe"),
      ),
      ...(skipped.length === 0
        ? []
        : [
            el(
              "ul",
              { class: "theme-skipped hint", "aria-label": t("views.appearance.filesLeftOutOfThe") },
              ...skipped.map((entry) => el("li", null, el("code", null, entry.file), `: ${entry.reason}`)),
            ),
          ]),
    );
    paintPicks(themePicks());
  }

  function closeEditor() {
    editor.close();
    editor = null;
    title.textContent = t("views.appearance.themes");
    create.hidden = false;
    add.hidden = false;
    onEditing(false);
    showGallery();
  }

  // `id` is the theme changed, or null for a new one, which is picked once it is saved.
  function openEditor({ heading, id, name, start, keep }) {
    editor = themeEditor({
      name,
      palettes: start.palettes,
      actions: start.actions,
      tuned: start.tuned,
      async onSave({ name: named, palettes, managed }) {
        const target = id ?? freeId(idFromName(named));
        const base = palettes.light !== null ? "light" : "dark";
        const other = base === "light" ? "dark" : "light";
        const file = { version: 1, id: target, name: named, appearance: base, colors: palettes[base] };
        if (palettes[other] !== null) {
          file.variants = { [other]: palettes[other] };
        }
        await saveOwnTheme(target, { ...file, ...keep, ...(managed ? { managed: true } : {}) });
        closeEditor();
        if (id === null) {
          pick(findTheme(target));
        }
        toast("ok", t("views.appearance.namedSaved", { named }));
      },
      onCancel: closeEditor,
    });
    title.textContent = heading;
    create.hidden = true;
    add.hidden = true;
    body.replaceChildren(editor.element);
    onEditing(true);
    element.scrollIntoView({ block: "nearest" });
    editor.focus();
  }

  // A new theme starts as the page is drawn now, from the theme picked for each scheme, so that
  // tuning what is in use is a change away; a new background or accent makes it the generator's.
  function createTheme() {
    const picks = themePicks();
    const start = startingPoint({ light: findTheme(picks.light), dark: findTheme(picks.dark) });
    openEditor({ heading: t("views.appearance.newTheme"), id: null, name: "", start, keep: {} });
  }

  function duplicate(theme) {
    const name = t("views.appearance.labelCopy", { label: theme.label }).slice(0, NAME_UNITS);
    openEditor({ heading: t("views.appearance.copyOfLabel", { label: theme.label }), id: null, name, start: copyOf(theme), keep: {} });
  }

  function edit(theme) {
    const keep = theme.file.collection === undefined ? {} : { collection: theme.file.collection };
    openEditor({ heading: t("views.appearance.editLabel", { label: theme.label }), id: theme.id, name: theme.label, start: copyOf(theme), keep });
  }

  async function remove(theme) {
    const confirmed = await confirmDialog({
      title: t("views.appearance.deleteLabel", { label: theme.label }),
      message: t("views.appearance.itsFileGoesFromDot"),
      confirmLabel: t("views.appearance.delete"),
      danger: true,
      focusCancel: true,
    });
    if (confirmed) {
      await deleteOwnTheme(theme.id);
      toast("ok", t("views.appearance.labelDeleted", { label: theme.label }));
    }
  }

  // A file the owner adds: a theme file or its short form, or a VS Code colour theme, kept as a theme.
  async function addFrom(file) {
    if (file.size > MOST_FILE_BYTES) {
      throw new Error(`${file.name} is larger than a theme file can be.`);
    }
    const theme = importedFile(await file.text());
    const id = freeId(theme.id ?? idFromName(theme.name));
    await saveOwnTheme(id, { ...theme, id });
    toast("ok", t("views.appearance.nameAdded", { name: theme.name }));
  }

  create.addEventListener("click", createTheme);
  add.addEventListener("click", () => chooser.click());
  chooser.addEventListener("change", () => {
    const [file] = chooser.files;
    chooser.value = "";
    if (file !== undefined) {
      attempt(() => addFrom(file));
    }
  });
  showGallery();
  const stopPicks = onThemeChange(paintPicks);
  const stopList = onThemesChange(() => {
    if (editor === null) {
      showGallery();
    }
  });
  return {
    element,
    dispose() {
      stopPicks();
      stopList();
      if (editor !== null) {
        editor.close();
      }
    },
  };
}

// The value of "Another family…" in a family's menu, which no stack has.
const ANOTHER = "another";
const TYPED_HINT = t("views.appearance.lettersDigitsSpacesQuotesDots");

// An on/off setting of appearance/settings.js, whose values are "on" and "off".
function onOffSetting({ label, hint, setting }) {
  const toggle = switchSetting({
    label,
    hint,
    read: () => settingValue(setting) === "on",
    write: (on) => setValue(setting, on ? "on" : "off"),
    onToggled: () => toggle.paint(),
  });
  toggle.paint();
  return toggle;
}

// `after` runs once the value is kept, for the controls whose defaults follow this one (item 2836).
function rangeOf({ label, hint, setting, min, max, step, unit, after = () => undefined }) {
  return rangeSetting({
    label,
    hint,
    min,
    max,
    step,
    format: (value) => `${value}${unit}`,
    read: () => settingValue(setting),
    write: (value) => {
      setValue(setting, value);
      after();
    },
  });
}

// A family of the type (with Dot's stacks to start from): the stack Dot draws with, the others it offers, or
// "Another family…", which opens a field for families typed, a comma between two; a family typed goes before the stack
// it replaces. What the field cannot take is said under it and not kept.
function familySetting({ label, hint, setting, stacks }) {
  const select = el(
    "select",
    { class: "select sm", "aria-label": label },
    ...stacks.map((stack) => el("option", { value: stack.id }, stack.label)),
    el("option", { value: ANOTHER }, t("views.appearance.anotherFamily")),
  );
  const field = el("input", {
    class: "input",
    type: "text",
    maxlength: "200",
    placeholder: t("views.appearance.aFamilyOrSeveralWith"),
    "aria-label": t("views.appearance.labelAnotherFamily", { label }),
  });
  const note = el("div", { class: "hint family-note" }, hint);
  const offered = (value) => stacks.some((stack) => stack.id === value);
  function paint() {
    const value = settingValue(setting);
    select.value = offered(value) ? value : ANOTHER;
    field.hidden = offered(value);
    field.value = offered(value) ? "" : value;
    field.removeAttribute("aria-invalid");
    note.removeAttribute("data-invalid");
    note.textContent = hint;
  }
  select.addEventListener("change", () => {
    if (select.value === ANOTHER) {
      field.hidden = false;
      field.focus();
      return;
    }
    setValue(setting, select.value);
    paint();
  });
  field.addEventListener("change", () => {
    const typed = field.value.trim();
    if (typed !== "" && !accepts(setting, typed)) {
      field.setAttribute("aria-invalid", "true");
      note.setAttribute("data-invalid", "");
      note.textContent = TYPED_HINT;
      return;
    }
    setValue(setting, typed);
    paint();
  });
  // Left empty, "Another family…" goes back to the family in use.
  field.addEventListener("blur", () => {
    if (field.value.trim() === "") {
      paint();
    }
  });
  paint();
  const element = el(
    "div",
    { class: "setting" },
    el("div", { class: "row" }, el("span", { class: "grow" }, label), select),
    field,
    note,
  );
  return { element };
}

// A line of type drawn on the tokens a setting writes, so that it follows the setting as it moves.
function preview(kind, words) {
  return el("div", { class: "type-preview", "data-preview": kind }, words);
}

/**
 * The interface: the contrast and the chat's width (item 127), the density, and the layout this browser starts with,
 * which follows the theme picked for light until a switch is set.
 */
function interfaceCard() {
  const contrast = rangeOf({
    label: t("views.appearance.contrast"),
    hint: t("views.appearance.howFarTheTextAnd"),
    setting: CONTRAST,
    min: 50,
    max: 200,
    step: 5,
    unit: "%",
  });
  const width = choiceSetting({
    label: t("views.appearance.chatWidth"),
    hint: t("views.appearance.howWideTheHomeAnd"),
    options: [
      { id: "comfortable", label: t("views.appearance.comfortable"), hint: t("views.appearance.dotSOwnWidth") },
      { id: "wide", label: t("views.appearance.wide"), hint: t("views.appearance.widerThanUsual") },
      { id: "full", label: t("views.appearance.full"), hint: t("views.appearance.asWideAsTheWindow") },
    ],
    selected: settingValue(CHAT_WIDTH),
    onSelect: (id) => setValue(CHAT_WIDTH, id),
  });
  // The owner's ask of 2026-12-01 (item 2283): Dot's words on a fill of their own, or on none.
  const messages = choiceSetting({
    label: t("views.appearance.dotSMessages"),
    hint: t("views.appearance.whetherWhatDotSaysStands"),
    options: [
      { id: "bubble", label: t("views.appearance.inABubble"), hint: t("views.appearance.onAFillOfTheirOwn") },
      { id: "plain", label: t("views.appearance.plain"), hint: t("views.appearance.onTheChatSOwnGround") },
    ],
    selected: settingValue(DOT_MESSAGES),
    onSelect: (id) => setValue(DOT_MESSAGES, id),
  });
  const density = choiceSetting({
    label: t("views.appearance.density"),
    hint: t("views.appearance.howCloseTheRowsCards"),
    options: DENSITIES.map((option) => ({ id: option.id, label: option.label, hint: option.hint })),
    selected: currentDensity(),
    onSelect: chooseDensity,
  });
  const work = choiceSetting({
    label: t("views.appearance.workInAChat"),
    hint: t("views.appearance.whatAConversationShowsWhile"),
    options: WORK_SHOWN.map((option) => ({ id: option.id, label: option.label, hint: option.hint })),
    selected: currentWork(),
    onSelect: chooseWork,
  });
  const layoutNote = el("div", { class: "hint grow" });
  const fold = switchSetting({
    label: t("views.appearance.foldSteps"),
    hint: t("views.appearance.theStepsOfAStretch"),
    read: foldSteps,
    write: setFoldSteps,
    onToggled: paint,
  });
  const inspector = switchSetting({
    label: t("views.appearance.sidePanel"),
    hint: t("views.appearance.onWideWindowsAChat"),
    read: showInspector,
    write: setShowInspector,
    onToggled: paint,
  });
  const reset = el(
    "button",
    {
      class: "btn sm",
      type: "button",
      onclick: () => {
        followTheme();
        paint();
      },
    },
    t("views.appearance.defaultLayout"),
  );
  function paint() {
    fold.paint();
    inspector.paint();
    reset.disabled = !hasOwnLayout();
    layoutNote.textContent = hasOwnLayout()
      ? t("views.appearance.customLayoutChoices")
      : t("views.appearance.defaultLayoutChoices");
  }
  paint();
  const element = section(
    t("views.appearance.interface"),
    el(
      "div",
      { class: "card-pad stack" },
      contrast.element,
      width.element,
      messages.element,
      density.element,
      work.element,
      fold.element,
      inspector.element,
      el("div", { class: "setting" }, el("div", { class: "row" }, layoutNote, reset)),
    ),
  );
  return { element, dispose: onThemeChange(paint) };
}

// The slide of the panels (item 127) and the faces that move (item 103): the home's, the run page's and the previews;
// off leaves every face still. While the system asks for less motion every face holds still and no panel slides
// whatever the settings say (item 107); the note says so, and where the system's own switch is.
function motionCard() {
  const panels = rangeOf({
    label: t("views.appearance.panelAnimation"),
    hint: t("views.appearance.howLongTheSidebarAnd"),
    setting: PANEL_MOTION,
    min: 0,
    max: 400,
    step: 25,
    unit: " ms",
  });
  const faces = switchSetting({
    label: t("views.appearance.facesThatMove"),
    hint: t("views.appearance.dotSFaceOnThe"),
    read: facesMove,
    write: setFacesMove,
    onToggled: () => faces.paint(),
  });
  const motionNote = el(
    "div",
    { class: "hint", "data-reduced-motion": "" },
    t("views.appearance.yourSystemReducesMotionSo"),
  );
  faces.element.append(motionNote);
  const paintMotion = () => {
    motionNote.hidden = !REDUCED_MOTION.matches;
  };
  REDUCED_MOTION.addEventListener("change", paintMotion);
  paintMotion();
  faces.paint();
  const element = section(t("views.appearance.motion"), el("div", { class: "card-pad stack" }, panels.element, faces.element));
  return { element, dispose: () => REDUCED_MOTION.removeEventListener("change", paintMotion) };
}

// The names of the families every face offers (item 1062), by their ids in appearance/settings.js (`FOLLOWING_STACKS`).
const FAMILY_NAMES = {
  interface: t("views.appearance.theInterfaceS"),
  mono: t("views.appearance.theCodeS"),
  system: t("views.appearance.system"),
  inter: "Inter",
  serif: t("views.appearance.serif"),
  "geist-mono": "Geist Mono",
  "sf-mono": "SF Mono",
  menlo: "Menlo",
};

// A weight of one of the faces (item 1062), from the weights every face offers.
function weightSetting({ label, hint, setting }) {
  const select = el(
    "select",
    { class: "select sm", "aria-label": label },
    ...WEIGHTS.map((option) => el("option", { value: String(option.id) }, option.label)),
  );
  select.value = String(settingValue(setting));
  select.addEventListener("change", () => setValue(setting, Number(select.value)));
  const element = el(
    "div",
    { class: "setting" },
    el("div", { class: "row" }, el("span", { class: "grow" }, label), select),
    el("div", { class: "hint" }, hint),
  );
  return { element };
}

/**
 * One face of the type (item 1062): its family, its weight and its size, the same three for every face (the sidebar's and
 * the details panel's, which keep the interface's weight, have two), and a line drawn in it. `own` names the family it has by default; `size` is its size's setting and range.
 */
function faceGroup({ name, own, family, weight = undefined, size, sample }) {
  const familyRow = familySetting({
    label: t("views.appearance.nameFont", { name }),
    hint: t("views.appearance.itsOwnIsOwn", { own }),
    setting: family,
    stacks: [{ id: "", label: t("views.appearance.defaultOwn", { own }) }, ...family.stacks.map((id) => ({ id, label: FAMILY_NAMES[id] }))],
  });
  // The sidebar and the details panel have no weight of their own: they keep the interface's.
  const weightRow =
    weight === undefined
      ? null
      : weightSetting({ label: t("views.appearance.nameWeight", { name }), hint: t("views.appearance.regularIsItsOwn"), setting: weight });
  return [
    el("h3", { class: "setting-group-name" }, name),
    familyRow.element,
    weightRow?.element ?? null,
    size.element,
    sample,
  ];
}

/** The type (items 127, 331 and 1062): the interface, the answers, the message box and the code, each with its family,
 * its weight and its size, and the sidebar and the details panel, each with its family and its size; then the smoothing of every face and the wrapping of code. */
function typeCard() {
  // Every size that follows another until it is set: the interface's moves the answers', the sidebar's, the details panel's
  // and (through the answers') the message box's; the answers' moves the message box's. A control is painted anew
  // whenever what it follows changes, its slider, its number and its accessibility value together (item 2836).
  const sizes = [];
  const repaint = (...controls) => {
    for (const control of controls) {
      control.paint();
    }
  };
  const answersSize = rangeOf({
    label: t("views.appearance.answersSize"),
    hint: t("views.appearance.dotSAnswersAndYour"),
    setting: ANSWER_SIZE,
    min: ANSWER_SIZE.least,
    max: ANSWER_SIZE.most,
    step: 1,
    unit: " px",
    after: () => repaint(composerSize),
  });
  const interfaceSize = rangeSetting({
    label: t("views.appearance.interfaceSize"),
    hint: t("views.appearance.labelsListsAndHeadingsAnd"),
    min: INTERFACE_SIZE.least,
    max: INTERFACE_SIZE.most,
    step: 1,
    format: (value) => `${value} px`,
    read: () => settingValue(INTERFACE_SIZE),
    write: (value) => {
      setValue(INTERFACE_SIZE, value);
      // The sizes that follow this one are read anew: until set, each is this one's.
      repaint(...sizes);
    },
  });
  const sidebarSize = rangeOf({
    label: t("views.appearance.sidebarSize"),
    hint: t("views.appearance.theChatsAndAgentsOfThe"),
    setting: SIDEBAR_SIZE,
    min: SIDEBAR_SIZE.least,
    max: SIDEBAR_SIZE.most,
    step: 1,
    unit: " px",
  });
  const detailsSize = rangeOf({
    label: t("views.appearance.detailsPanelSize"),
    hint: t("views.appearance.theSectionsOfTheRight"),
    setting: DETAILS_SIZE,
    min: DETAILS_SIZE.least,
    max: DETAILS_SIZE.most,
    step: 1,
    unit: " px",
  });
  const composerSize = rangeOf({
    label: t("views.appearance.messageBoxSize"),
    hint: t("views.appearance.theMessageSOwnSizeUntil"),
    setting: COMPOSER_SIZE,
    min: COMPOSER_SIZE.least,
    max: COMPOSER_SIZE.most,
    step: 1,
    unit: " px",
  });
  sizes.push(answersSize, sidebarSize, detailsSize, composerSize);
  const codeSize = rangeOf({
    label: t("views.appearance.codeSize"),
    hint: t("views.appearance.codeBlocksFilesAndChanges"),
    setting: CODE_SIZE,
    min: 10,
    max: 18,
    step: 1,
    unit: " px",
  });
  const smoothing = onOffSetting({
    label: t("views.appearance.fontSmoothing"),
    hint: t("views.appearance.thinnerStrokesOnAMac"),
    setting: SMOOTHING,
  });
  const wrap = onOffSetting({
    label: t("views.appearance.wrapLongLinesOfCode"),
    hint: t("views.appearance.aLongLineOfCode"),
    setting: WRAP_CODE,
  });
  const element = section(
    t("views.appearance.type"),
    el(
      "div",
      { class: "card-pad stack" },
      ...faceGroup({
        name: t("views.appearance.interface2"),
        own: t("views.appearance.theSystemS"),
        family: INTERFACE_FONT,
        weight: INTERFACE_WEIGHT,
        size: interfaceSize,
        sample: preview("interface", t("views.appearance.dotReadsThePageFills")),
      }),
      ...faceGroup({
        name: t("views.appearance.answers"),
        own: t("views.appearance.theThemeS"),
        family: ANSWER_FONT,
        weight: ANSWER_WEIGHT,
        size: answersSize,
        sample: preview("answers", t("views.appearance.theReportIsReadyThree")),
      }),
      ...faceGroup({
        name: t("views.appearance.sidebar"),
        own: t("views.appearance.theInterfaceS2"),
        family: SIDEBAR_FONT,
        size: sidebarSize,
        sample: preview("sidebar", t("views.appearance.fixTheLoginTestChats")),
      }),
      ...faceGroup({
        name: t("views.appearance.detailsPanel"),
        own: t("views.appearance.theInterfaceS2"),
        family: DETAILS_FONT,
        size: detailsSize,
        sample: preview("details", t("views.appearance.threeHelpersFinishedTheLast")),
      }),
      ...faceGroup({
        name: t("views.appearance.messageBox"),
        own: t("views.appearance.theInterfaceS2"),
        family: COMPOSER_FONT,
        weight: COMPOSER_WEIGHT,
        size: composerSize,
        sample: preview("composer", t("views.appearance.summariseTheThreeNewestFiles")),
      }),
      ...faceGroup({
        name: t("views.appearance.code"),
        own: "Geist Mono",
        family: CODE_FONT,
        weight: CODE_WEIGHT,
        size: codeSize,
        sample: preview("code", 'const files = await list("~/Desktop"); // the three newest, by the time they changed'),
      }),
      wrap.element,
      el("h3", { class: "setting-group-name" }, t("views.appearance.everyFace")),
      smoothing.element,
    ),
  );
  return { element };
}

/** Draw the Appearance tab into `root`. Returns the function that stops its listeners. */
export function mount(root, ctx) {
  const schemes = schemeCards();
  const appIcons = appIconCards();
  const look = interfaceCard();
  const motion = motionCard();
  const others = [
    section(t("views.appearance.colourScheme"), el("div", { class: "card-pad" }, schemes.element)),
    section(t("views.appearance.appIcon"), appIcons.element),
    typeCard().element,
    look.element,
    motion.element,
  ];
  const themes = themesCard((editing) => {
    for (const card of others) {
      card.hidden = editing;
    }
  });
  ctx.head.setLead(t("views.appearance.howDotLooksInThis"));
  root.append(
    others[0],
    themes.element,
    ...others.slice(1),
  );
  return () => {
    schemes.dispose();
    appIcons.dispose();
    themes.dispose();
    look.dispose();
    motion.dispose();
  };
}
