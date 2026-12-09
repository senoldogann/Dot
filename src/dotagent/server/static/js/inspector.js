// The side panel of the run page: one rounded card whose sections stand one under the other, divided by hairlines (item
// 2173, the owner's ask after a developer tool's thread details): what came of the task, its recap and plan, the
// Lineage and the Automations of its chat, its changes and what it made, read and remembered, the agent, Dot's computer
// and the Mac's screen, its facts and cost. Each viewer chooses which of them it shows (the checklist of
// the head's button, with Reset to default) and their order (a section's grip, dragged, or moved by the arrow keys),
// kept in the browser (panelorder.js; the storage is wrapped as every preference is, prefs.js). A section hidden from
// the panel reads nothing (`onShown`), and a section with nothing to show is not drawn (run.css). On a wide page the
// panel sits beside the conversation when the reader wants it (see layout.js), sliding in and out (item 220); on a
// narrow page it is a drawer that the button in the header slides in over the conversation, and on a phone a sheet
// that rises from the bottom (item 296). A file the conversation carries or names takes the panel while it is open
// (item 195, filepanel.js).

import { imageUrl } from "./api.js";
import { el, motionMs } from "./dom.js";
import { fileView } from "./filepanel.js";
import { icon } from "./icons.js";
import { panelSection } from "./panels.js";
import { arrangeSections, defaultChoices, dropBefore, parseChoices, withLeftOut, withMoved, withShown } from "./panelorder.js";
import { readPref, writePref } from "./prefs.js";
import { PHONE, setShowInspector, showInspector } from "./layout.js";
import { onThemeChange } from "./theme.js";
import { showImage } from "./ui.js";
import { t } from "./i18n.js";

// The page needs this much width for a readable column next to the panel.
const MIN_WIDTH_PX = 960;
const REDUCED_MOTION = window.matchMedia("(prefers-reduced-motion: reduce)");
const STRIP_LIMIT = 24;
// The sections' order and which of them show, for every run page of this browser (panelorder.js).
const SECTIONS_KEY = "dot.panelSections";
// A phone's sheet follows a drag of its head once it has gone this far down, and closes when let go past the second.
const DRAG_SLOP_PX = 6;
const DRAG_CLOSE_PX = 96;
// A section dragged this near the top or the foot of the panel's scroll scrolls it, this far a frame.
const EDGE_SCROLL_PX = 40;
const EDGE_STEP_PX = 10;
// The checklist keeps this far from the window's edges.
const MENU_EDGE_PX = 8;

/**
 * A section of the panel as the page gives it: its id, the name the checklist says, whether a viewer who chose nothing
 * sees it, and the nodes it holds (panel sections, each of which hides itself while it has nothing).
 * @typedef {{ id: string, label: string, shownAtFirst: boolean, nodes: (HTMLElement | null)[] }} InspectorSection
 */

/**
 * The panel for a run page whose frame is `layout`, its `sections` (`InspectorSection[]`, in the order a viewer who
 * chose nothing sees them) and the `leftOut` ones the page does not show (developer mode, item 3020), which keep their
 * place and their choice in what the browser keeps; the screenshots go at the end of the section `screensIn`. The frame gets
 * `data-inspector="on"` while the panel sits beside the conversation and `"off"` otherwise, and `data-file="on"` while
 * a file takes it. `onShown(id, shown)` hears that a section came into the panel or left it (and once for each, as the
 * panel is made), so that a section the viewer hid reads nothing. Returns `element` (the panel) and `scrim` (the veil
 * behind the drawer), both to put inside the frame, `toggle` (the header button that shows or hides the panel),
 * `arrange()` (call it once the frame is on the page), `addImage(name)`, `isShown(id)`, `openSection(id)` (show the
 * section `id`, the drawer opened for it and the section scrolled to; a section the viewer hid is shown again),
 * `peekSection(id)` (show the panel beside the conversation for now at that section, the reader's choices kept, item
 * 354), `showFile(source, opener)` (see `fileView`; `opener` gets the focus back when the file closes),
 * `restoreFile(source)` (the file the page kept, shown again without taking the focus, beside the conversation only) and
 * `dispose()`. `onFile(source)` hears a file shown (its source) or closed (null), for the page to keep it while the chat
 * goes on at its next run (item 406).
 * @param {{ layout: HTMLElement, sections: InspectorSection[], leftOut?: InspectorSection[], screensIn: string, onFile: (source: unknown) => void,
 *   onShown: (id: string, shown: boolean) => void }} options
 */
export function createInspector({ layout, sections, leftOut = [], screensIn, onFile, onShown }) {
  const names = [];
  const thumbs = [];
  let selected = -1;
  let pinned = false;
  let currentUrl = null;
  let measuredWidth = -1;
  let drawerOpen = false;

  const caption = el("span", { class: "small muted" });
  const preview = el("button", { class: "inspector-shot", type: "button" });
  const strip = el("div", { class: "inspector-strip" });
  // The screenshots stand in the panel once there is one (run.css draws no empty section).
  const screens = panelSection({
    id: "run-screen",
    title: t("inspector.screenshots"),
    foldable: true,
    actions: caption,
    body: el("div", { class: "stack tight" }, preview, strip),
  }).element;
  screens.hidden = true;
  const closeButton = el(
    "button",
    { class: "icon-btn inspector-close", type: "button", title: t("inspector.close"), "aria-label": t("inspector.closeTheDetails"), onclick: () => setDrawer(false) },
    icon("x"),
  );

  // ------------------------------------------------------------------------------------------------- sections
  // A section the page leaves out (`leftOut`, as developer mode does, item 3020) has no group and no row, but keeps its
  // place and its choice in what this browser keeps, so that it comes back as the viewer left it.
  const defaults = sections.map(({ id, shownAtFirst }) => ({ id, shownAtFirst }));
  const everyDefault = [...defaults, ...leftOut.map(({ id, shownAtFirst }) => ({ id, shownAtFirst }))];
  const leftOutIds = new Set(leftOut.map(({ id }) => id));
  let kept = arrangeSections(everyDefault, parseChoices(readPref(SECTIONS_KEY)));
  let choices = kept.filter((choice) => !leftOutIds.has(choice.id));
  const groups = new Map(
    sections.map(({ id, label: sectionLabel, nodes }) => {
      const grip = el(
        "button",
        {
          class: "inspector-grip",
          type: "button",
          title: t("inspector.dragToMove"),
          "aria-label": t("inspector.moveLabel", { label: sectionLabel }),
          "aria-roledescription": t("inspector.handle"),
        },
        icon("grip"),
      );
      const group = el(
        "div",
        { class: "inspector-group", dataset: { section: id } },
        grip,
        ...nodes,
        id === screensIn ? screens : null,
      );
      grip.addEventListener("pointerdown", (event) => startDrag(event, id));
      grip.addEventListener("keydown", (event) => moveByKey(event, id));
      return [id, { id, label: sectionLabel, group, grip }];
    }),
  );
  const list = el("div", { class: "inspector-list" });
  // Where a dragged section would land: a line between two sections.
  const dropLine = el("div", { class: "inspector-drop", "aria-hidden": "true", hidden: true });
  // The order and the choice as a viewer hears them: a section moved by its keys says where it stands now.
  const announcer = el("div", { class: "visually-hidden", "aria-live": "polite" });

  /** Put the sections in the viewer's order, each shown or not, and tell the page of each section that came or went. */
  function paintSections(before) {
    list.replaceChildren(...choices.map((choice) => groups.get(choice.id)?.group).filter((node) => node !== undefined));
    for (const choice of choices) {
      const shownBefore = before?.find((old) => old.id === choice.id)?.shown;
      const { group } = groups.get(choice.id);
      group.hidden = !choice.shown;
      if (shownBefore !== choice.shown) {
        onShown(choice.id, choice.shown);
      }
    }
    list.append(dropLine);
  }

  /** Take `next` as the viewer's choice: kept for every run page of this browser, and painted. */
  function choose(next) {
    const before = choices;
    choices = next;
    kept = withLeftOut(choices, kept);
    writePref(SECTIONS_KEY, JSON.stringify(kept));
    paintSections(before);
  }

  function isShown(id) {
    return choices.some((choice) => choice.id === id && choice.shown);
  }

  // ------------------------------------------------------------------------------------------- the checklist
  // The head's button opens "Show in details": a check for each section the panel shows, a tap to show or hide one (the
  // list stays open), and Reset to default under a line. Escape, a click outside or the button again closes it.
  const customize = el(
    "button",
    {
      class: "icon-btn inspector-customize",
      type: "button",
      title: t("inspector.showInDetails"),
      "aria-label": t("inspector.showInDetails"),
      "aria-haspopup": "menu",
      "aria-expanded": "false",
    },
    icon("ellipsis"),
  );
  let checklist = null;

  function checklistItems() {
    const rows = choices.map((choice) => {
      const { label: sectionLabel } = groups.get(choice.id);
      const row = el(
        "button",
        { class: "menu-item inspector-check", type: "button", role: "menuitemcheckbox", tabindex: "-1", "aria-checked": String(choice.shown), dataset: { section: choice.id } },
        el("span", { class: "inspector-check-mark", "aria-hidden": "true" }, icon("check")),
        el("span", { class: "menu-label" }, sectionLabel),
      );
      row.addEventListener("click", () => {
        choose(withShown(choices, choice.id, !isShown(choice.id)));
        row.setAttribute("aria-checked", String(isShown(choice.id)));
      });
      return row;
    });
    const reset = el("button", { class: "menu-item inspector-reset", type: "button", role: "menuitem", tabindex: "-1" }, el("span", { class: "menu-label" }, t("inspector.resetToDefault")));
    reset.addEventListener("click", () => {
      choose(defaultChoices(defaults));
      closeChecklist(true);
    });
    return { rows, reset };
  }

  function openChecklist() {
    const { rows, reset } = checklistItems();
    const items = [...rows, reset];
    const element = el(
      "div",
      { class: "menu inspector-checklist", role: "menu", "aria-label": t("inspector.showInDetails"), tabindex: "-1" },
      el("div", { class: "inspector-checklist-title", "aria-hidden": "true" }, t("inspector.showInDetails")),
      ...rows,
      el("div", { class: "menu-separator", role: "separator" }),
      reset,
    );
    element.addEventListener("keydown", (event) => {
      const index = items.indexOf(/** @type {HTMLButtonElement} */ (document.activeElement));
      const last = items.length - 1;
      const next = { ArrowDown: index === last ? 0 : index + 1, ArrowUp: index <= 0 ? last : index - 1, Home: 0, End: last }[event.key];
      if (next !== undefined) {
        event.preventDefault();
        items[next].focus();
      } else if (event.key === "Escape" || event.key === "Tab") {
        event.preventDefault();
        closeChecklist(true);
      }
    });
    document.body.append(element);
    // Under the button, its right edge on the button's, inside the window: one read of each box, then one write.
    const at = customize.getBoundingClientRect();
    const width = element.offsetWidth;
    const height = element.offsetHeight;
    element.style.left = `${Math.max(MENU_EDGE_PX, Math.min(at.right - width, window.innerWidth - width - MENU_EDGE_PX))}px`;
    element.style.top = `${Math.max(MENU_EDGE_PX, Math.min(at.bottom + 4, window.innerHeight - height - MENU_EDGE_PX))}px`;
    checklist = element;
    customize.setAttribute("aria-expanded", "true");
    document.addEventListener("pointerdown", outsideChecklist, true);
    window.addEventListener("resize", dropChecklist);
    window.addEventListener("hashchange", dropChecklist);
    items[0].focus({ preventScroll: true });
  }

  function closeChecklist(giveBack) {
    if (checklist === null) {
      return;
    }
    checklist.remove();
    checklist = null;
    customize.setAttribute("aria-expanded", "false");
    document.removeEventListener("pointerdown", outsideChecklist, true);
    window.removeEventListener("resize", dropChecklist);
    window.removeEventListener("hashchange", dropChecklist);
    if (giveBack) {
      customize.focus({ preventScroll: true });
    }
  }

  function dropChecklist() {
    closeChecklist(false);
  }

  function outsideChecklist(event) {
    if (checklist !== null && !checklist.contains(event.target) && !customize.contains(event.target)) {
      closeChecklist(false);
    }
  }

  customize.addEventListener("click", () => {
    if (checklist === null) {
      openChecklist();
    } else {
      closeChecklist(false);
    }
  });

  // ------------------------------------------------------------------------------------------- reordering
  // A section's grip (at its top left, shown under the pointer and with the focus; always, faintly, on a touch screen)
  // drags it: the boxes of the sections are read once as the drag begins, the section then follows the pointer as a
  // transform and a line says where it lands, so that a move lays nothing out again; let go, it is put there once.
  let dragging = null;

  function shownGroups() {
    return choices.filter((choice) => choice.shown).map((choice) => groups.get(choice.id));
  }

  function startDrag(event, id) {
    if (!event.isPrimary || event.button !== 0 || dragging !== null) {
      return;
    }
    event.preventDefault();
    const { group, grip } = groups.get(id);
    // One read of every box, relative to the list (body.scrollTop counted, so a scroll during the drag is too).
    const listTop = list.getBoundingClientRect().top;
    const others = shownGroups()
      .filter((other) => other.id !== id)
      .map((other) => {
        const box = other.group.getBoundingClientRect();
        return { id: other.id, top: box.top - listTop, middle: box.top - listTop + box.height / 2 };
      });
    const box = group.getBoundingClientRect();
    dragging = {
      id,
      grip,
      group,
      pointer: event.pointerId,
      startY: event.clientY,
      startScroll: body.scrollTop,
      top: box.top - listTop,
      height: box.height,
      listHeight: list.getBoundingClientRect().height,
      others,
      lastY: event.clientY,
      frame: 0,
      before: null,
    };
    grip.setPointerCapture(event.pointerId);
    group.dataset.dragging = "true";
    dropLine.hidden = false;
    placeDrag();
  }

  function placeDrag() {
    if (dragging === null) {
      return;
    }
    dragging.frame = 0;
    const offset = dragging.lastY - dragging.startY + (body.scrollTop - dragging.startScroll);
    dragging.group.style.transform = `translateY(${offset}px)`;
    const centre = dragging.top + offset + dragging.height / 2;
    dragging.before = dropBefore(dragging.others, centre);
    const target = dragging.others.find((other) => other.id === dragging.before);
    dropLine.style.transform = `translateY(${target === undefined ? dragging.listHeight : target.top}px)`;
  }

  function followDrag(event) {
    if (dragging === null || event.pointerId !== dragging.pointer) {
      return;
    }
    dragging.lastY = event.clientY;
    // Near the top or the foot of the scroll, the scroll goes with the section.
    const view = body.getBoundingClientRect();
    if (event.clientY < view.top + EDGE_SCROLL_PX) {
      body.scrollTop -= EDGE_STEP_PX;
    } else if (event.clientY > view.bottom - EDGE_SCROLL_PX) {
      body.scrollTop += EDGE_STEP_PX;
    }
    if (dragging.frame === 0) {
      dragging.frame = requestAnimationFrame(placeDrag);
    }
  }

  function endDrag(event, commit) {
    if (dragging === null || event.pointerId !== dragging.pointer) {
      return;
    }
    const { id, group, frame, grip } = dragging;
    cancelAnimationFrame(frame);
    placeDrag();
    const before = dragging.before;
    dragging = null;
    group.style.transform = "";
    delete group.dataset.dragging;
    dropLine.hidden = true;
    if (grip.hasPointerCapture(event.pointerId)) {
      grip.releasePointerCapture(event.pointerId);
    }
    if (commit) {
      choose(withMoved(choices, id, before));
    }
  }

  list.addEventListener("pointermove", followDrag);
  list.addEventListener("pointerup", (event) => endDrag(event, true));
  list.addEventListener("pointercancel", (event) => endDrag(event, false));

  // The arrow keys on a grip move its section past the shown one above or below; the grip keeps the focus.
  function moveByKey(event, id) {
    if (event.key !== "ArrowUp" && event.key !== "ArrowDown") {
      return;
    }
    event.preventDefault();
    const shown = shownGroups().map((group) => group.id);
    const index = shown.indexOf(id);
    if (event.key === "ArrowUp" && index > 0) {
      choose(withMoved(choices, id, shown[index - 1]));
    } else if (event.key === "ArrowDown" && index < shown.length - 1) {
      choose(withMoved(choices, id, index + 2 < shown.length ? shown[index + 2] : null));
    } else {
      return;
    }
    const { grip, label: sectionLabel } = groups.get(id);
    grip.focus({ preventScroll: true });
    const at = shownGroups().findIndex((group) => group.id === id);
    announcer.textContent = t("inspector.movedTo", { label: sectionLabel, value: at + 1, length: shown.length });
  }

  // ------------------------------------------------------------------------------------------------- the card
  // A phone's sheet has a grabber over its head (run.css).
  const grabber = el("div", { class: "inspector-grabber", "aria-hidden": "true" });
  const head = el(
    "div",
    { class: "inspector-head" },
    grabber,
    el("h2", { class: "inspector-title" }, t("inspector.details")),
    customize,
    closeButton,
  );
  // The head stays where it is and the sections under it scroll.
  const body = el("div", { class: "inspector-body" }, list, announcer);
  const element = el("aside", { class: "inspector", "aria-label": t("inspector.taskDetails"), hidden: true }, head, body);
  paintSections(null);

  /** Scroll the panel to the section `id` (the top for the first one). */
  function scrollToSection(id) {
    const { group } = groups.get(id);
    body.scrollTop = group.offsetTop - list.offsetTop;
  }

  const scrim = el("div", { class: "inspector-scrim", hidden: true, onclick: () => setDrawer(false) });
  const toggle = el(
    "button",
    { class: "icon-btn", type: "button", title: t("inspector.showTheDetails"), "aria-label": t("inspector.taskDetails"), "aria-pressed": "false" },
    icon("panelRight"),
  );

  preview.addEventListener("click", () => {
    if (currentUrl !== null) {
      showImage(currentUrl, caption.textContent);
    }
  });

  // ---------------------------------------------------------------------------------------------- screens
  function label(index) {
    return t("inspector.screenshotValueOfLength", { value: index + 1, length: names.length });
  }

  function select(index) {
    selected = index;
    currentUrl = null;
    caption.textContent = label(index);
    preview.setAttribute("aria-label", t("inspector.labelShowAtFullSize", { label: label(index) }));
    const image = el("img", { alt: label(index) });
    preview.replaceChildren(image);
    imageUrl(names[index]).then(
      (url) => {
        if (selected === index) {
          currentUrl = url;
          image.src = url;
        }
      },
      (error) => {
        if (selected === index) {
          preview.replaceChildren(el("span", { class: "small muted" }, t("inspector.imageUnavailableMessage", { message: error.message })));
        }
      },
    );
    for (const thumb of thumbs) {
      thumb.button.setAttribute("aria-pressed", String(thumb.index === index));
    }
  }

  function addThumb(index) {
    const image = el("img", { alt: "", loading: "lazy" });
    const button = el(
      "button",
      {
        class: "inspector-thumb",
        type: "button",
        "aria-pressed": "false",
        "aria-label": t("inspector.screenshotValue", { value: index + 1 }),
        onclick: () => {
          pinned = index !== names.length - 1;
          select(index);
        },
      },
      image,
    );
    imageUrl(names[index]).then(
      (url) => {
        image.src = url;
      },
      (error) => {
        console.warn("a screenshot could not be loaded", error);
        button.disabled = true;
      },
    );
    thumbs.push({ index, button });
    strip.append(button);
    if (thumbs.length > STRIP_LIMIT) {
      thumbs.shift().button.remove();
    }
    strip.scrollLeft = strip.scrollWidth;
  }

  function addImage(name) {
    if (names.includes(name)) {
      return;
    }
    names.push(name);
    screens.hidden = false;
    addThumb(names.length - 1);
    if (pinned) {
      caption.textContent = label(selected);
    } else {
      select(names.length - 1);
    }
  }

  // --------------------------------------------------------------------------------------------- placement
  /** Show the panel in the way the width allows: beside the conversation (when wanted) or as a drawer (when opened). */
  function arrange() {
    measuredWidth = layout.clientWidth;
    const room = measuredWidth >= MIN_WIDTH_PX;
    if (room) {
      drawerOpen = false;
    }
    const wanted = showInspector() || file !== null || peeking;
    element.dataset.mode = room ? "docked" : "drawer";
    if (room) {
      clearTimeout(hideTimer);
      hideTimer = null;
      scrim.hidden = true;
      delete element.dataset.open;
      delete scrim.dataset.open;
      dock(wanted);
    } else {
      stopLeaving();
      layout.dataset.inspector = "off";
      showDrawer(drawerOpen);
    }
    const shown = room ? wanted : drawerOpen;
    toggle.setAttribute("aria-pressed", String(shown));
    toggle.title = shown ? t("inspector.hideTheDetails") : t("inspector.showTheDetails");
  }

  // Beside the conversation the panel slides in as it is shown and out before it hides (item 220): the conversation
  // makes room for it at once and takes the room back once the slide has had its time; under reduced motion it comes
  // and goes at once.
  let leaveTimer = null;
  function dock(wanted) {
    if (wanted) {
      stopLeaving();
      layout.dataset.inspector = "on";
      element.hidden = false;
      return;
    }
    if (element.hidden || REDUCED_MOTION.matches) {
      stopLeaving();
      hideDocked();
      return;
    }
    if (leaveTimer === null) {
      element.dataset.leaving = "true";
      leaveTimer = setTimeout(() => {
        leaveTimer = null;
        hideDocked();
      }, motionMs("--motion-panel"));
    }
  }

  function stopLeaving() {
    clearTimeout(leaveTimer);
    leaveTimer = null;
    delete element.dataset.leaving;
  }

  function hideDocked() {
    delete element.dataset.leaving;
    element.hidden = true;
    layout.dataset.inspector = "off";
  }

  // The drawer slides (item 85): shown first, then opened once its first frame is laid out so the slide plays; closing,
  // it hides when the slide has had its time (the base duration), under reduced motion too.
  let hideTimer = null;
  function showDrawer(open) {
    clearTimeout(hideTimer);
    hideTimer = null;
    if (open) {
      element.hidden = false;
      scrim.hidden = false;
      element.getBoundingClientRect();
      element.dataset.open = "true";
      scrim.dataset.open = "true";
      return;
    }
    element.dataset.open = "false";
    scrim.dataset.open = "false";
    if (!element.hidden) {
      hideTimer = setTimeout(() => {
        element.hidden = true;
        scrim.hidden = true;
        hideTimer = null;
      }, motionMs("--motion-base"));
    }
  }

  function setDrawer(open) {
    if (!open && file !== null) {
      closeFile();
      return;
    }
    drawerOpen = open;
    arrange();
    (open ? closeButton : toggle).focus();
  }

  // ------------------------------------------------------------------------------------------------- a file
  // A file takes the panel: beside the conversation, at half of the page when the panel has only its own width, or over
  // all of a narrow page. Closing it gives the panel back as it was, and the focus to what opened it.
  let file = null;

  function dropFile() {
    const dropped = file;
    if (dropped !== null) {
      file = null;
      dropped.view.dispose();
      dropped.view.element.remove();
      delete element.dataset.file;
      delete layout.dataset.file;
    }
    return dropped;
  }

  /** Put the file of `source` in the panel; `opener` (a button, or null) gets the focus back when the file closes. */
  function placeFile(source, opener) {
    const drawerBefore = file === null ? drawerOpen : file.drawerBefore;
    dropFile();
    const view = fileView(source, closeFile);
    file = { view, opener, drawerBefore };
    element.append(view.element);
    element.dataset.file = "on";
    layout.dataset.file = "on";
    if (measuredWidth < MIN_WIDTH_PX) {
      drawerOpen = true;
    }
    arrange();
    onFile(source);
    return view;
  }

  function showFile(source, opener) {
    placeFile(source, opener).element.focus({ preventScroll: true });
  }

  /** The file the page kept while the chat went on (item 406): shown again where it was, the focus left to the box; a
   * narrow page, where the file would cover the conversation, lets it go. */
  function restoreFile(source) {
    if (measuredWidth < MIN_WIDTH_PX) {
      onFile(null);
      return;
    }
    placeFile(source, null);
  }

  function closeFile() {
    const dropped = dropFile();
    if (dropped === null) {
      return;
    }
    onFile(null);
    drawerOpen = dropped.drawerBefore;
    // A panel that was hidden before the file goes with it at once: its slide would show the tabs, not the file.
    if (measuredWidth >= MIN_WIDTH_PX && !showInspector()) {
      stopLeaving();
      hideDocked();
    }
    arrange();
    (dropped.opener?.isConnected ? dropped.opener : toggle).focus();
  }

  // A section shown by itself (item 354: Dot's computer when a run opens its browser) beside the conversation, without
  // becoming the reader's choice: the panel the reader chose comes back with the next page, and the panel's switch
  // hides it.
  let peeking = false;

  /** Show the panel beside the conversation for now at the section `id`, the reader's choices kept as they are. A
   * panel the reader has open stays where it is, a section the reader hid is not shown, and on a window too narrow for
   * the panel nothing changes (a phone has the button of its bar). */
  function peekSection(id) {
    if (file !== null || measuredWidth < MIN_WIDTH_PX || showInspector() || !isShown(id)) {
      return;
    }
    peeking = true;
    arrange();
    scrollToSection(id);
  }

  function endPeek() {
    if (peeking) {
      peeking = false;
      arrange();
    }
  }

  /** Show the section `id`, scrolled to: beside the conversation, or in the drawer opened for it (the buttons of a
   * phone's bar and the line over its composer, items 295 and 297). A section the reader hid is shown again, as the
   * reader asked for it. */
  function openSection(id) {
    closeChecklist(false);
    if (file !== null) {
      closeFile();
    }
    if (!isShown(id)) {
      choose(withShown(choices, id, true));
    }
    if (measuredWidth >= MIN_WIDTH_PX) {
      if (!showInspector()) {
        setShowInspector(true);
        arrange();
      }
    } else if (!drawerOpen) {
      setDrawer(true);
    }
    scrollToSection(id);
  }

  // A phone's sheet goes down with a drag of its head: let go far enough down it closes, else it springs back.
  let drag = null;
  function sheetShown() {
    return element.dataset.mode === "drawer" && drawerOpen && PHONE.matches;
  }
  head.addEventListener("pointerdown", (event) => {
    if (sheetShown() && event.isPrimary && event.button === 0 && !closeButton.contains(event.target) && !customize.contains(event.target)) {
      drag = { id: event.pointerId, from: event.clientY, down: 0 };
    }
  });
  head.addEventListener("pointermove", (event) => {
    if (drag === null || event.pointerId !== drag.id) {
      return;
    }
    // A mouse let go outside the head sends its head no let go: the next move, with no button down, ends the drag.
    if ((event.buttons & 1) === 0) {
      springBack();
      return;
    }
    drag.down = Math.max(0, event.clientY - drag.from);
    if (drag.down > DRAG_SLOP_PX) {
      head.setPointerCapture(event.pointerId);
      element.style.transition = "none";
      element.style.transform = `translateY(${drag.down}px)`;
    }
  });
  function springBack() {
    drag = null;
    element.style.transition = "";
    element.style.transform = "";
  }
  function letGo(event) {
    if (drag === null || event.pointerId !== drag.id) {
      return;
    }
    const { down } = drag;
    springBack();
    if (down > DRAG_CLOSE_PX) {
      setDrawer(false);
    }
  }
  // A drag that the system takes away (a cancel, or the capture lost) springs back wherever it was.
  function dropDrag(event) {
    if (drag !== null && event.pointerId === drag.id) {
      springBack();
    }
  }
  head.addEventListener("pointerup", letGo);
  head.addEventListener("pointercancel", dropDrag);
  head.addEventListener("lostpointercapture", dropDrag);

  toggle.addEventListener("click", () => {
    if (file !== null) {
      closeFile();
      return;
    }
    if (measuredWidth >= MIN_WIDTH_PX) {
      // A tab shown by itself goes as it came, the reader's choice of the panel untouched.
      if (peeking && !showInspector()) {
        peeking = false;
        arrange();
        return;
      }
      peeking = false;
      setShowInspector(!showInspector());
      arrange();
      return;
    }
    setDrawer(!drawerOpen);
  });

  // On the window, so that what answers Escape on the page (a menu, a popover) does so first and keeps it.
  function onKey(event) {
    if (event.key !== "Escape" || event.defaultPrevented) {
      return;
    }
    if (file !== null) {
      event.preventDefault();
      closeFile();
    } else if (drawerOpen) {
      setDrawer(false);
    }
  }

  window.addEventListener("keydown", onKey);

  // Only a change of width can change the answer, and the height of the page changes with every event of the run.
  const observer = new ResizeObserver(() => {
    if (layout.clientWidth !== measuredWidth) {
      arrange();
    }
  });
  observer.observe(layout);
  const stopTheme = onThemeChange(arrange);

  return {
    element,
    scrim,
    toggle,
    arrange,
    addImage,
    isShown,
    openSection,
    peekSection,
    endPeek,
    showFile,
    restoreFile,
    dispose: () => {
      closeChecklist(false);
      stopLeaving();
      dropFile();
      observer.disconnect();
      window.removeEventListener("keydown", onKey);
      stopTheme();
    },
  };
}
