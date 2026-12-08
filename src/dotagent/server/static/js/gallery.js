// One chat's Gallery. The daemon supplies its items; saving never sends it an arbitrary file URL.
import { api, blobUrl, query } from "./api.js";
import { dateTimeFull, el } from "./dom.js";
import { t, uiLocale } from "./i18n.js";
import { forgetSaved } from "./savedstate.js";
import { icon } from "./icons.js";
import { attempt, toast } from "./ui.js";
import { openViewer } from "./viewer.js";

/** @typedef {{id:string, kind:"image"|"video"|"file", source:"attachment"|"path"|"page", source_ref:string, name:string,
 * size:number|null, at:number, run_id:string, message_id:string, thumbnail_url:string|null,
 * view_url:string|null, download_url:string}} GalleryItem */

/** The Save next to an attachment or output in the conversation. The run page scopes the request to its chat. */
export function bubbleSave(source, ref, iconOnly = false) {
  return el(
    "button",
    { type: "button", class: "btn ghost sm gallery-bubble-save", "aria-label": t("gallery.save"), title: t("gallery.save"),
      dataset: { gallerySource: source, galleryRef: ref, galleryIcon: iconOnly ? "true" : "false" } },
    iconOnly ? icon("bookmark") : t("gallery.save"),
  );
}

function galleryPath(thread) {
  return `/threads/${encodeURIComponent(thread)}/gallery`;
}

/** A file Save handled by the containing chat. */
export function saveGalleryBubble(thread, event) {
  const button = event.target instanceof Element ? event.target.closest("button.gallery-bubble-save") : null;
  if (!(button instanceof HTMLButtonElement)) {
    return;
  }
  const { gallerySource, galleryRef } = button.dataset;
  if (gallerySource === undefined || galleryRef === undefined) {
    return;
  }
  // Attachment IDs already name the item within this chat; the screen can be showing a newer run.
  const run = gallerySource === "attachment" ? null : button.closest("[data-gallery-run]")?.getAttribute("data-gallery-run");
  save(button, `${galleryPath(thread)}/save`, { source: gallerySource, source_ref: galleryRef, ...(run ? { run_id: run } : {}) });
}

function save(button, path, body) {
  button.disabled = true;
  attempt(async () => {
    try {
      await api.post(path, body);
      forgetSaved();
      if (button.dataset.galleryIcon !== "true") {
        button.textContent = t("gallery.saved");
      }
      button.setAttribute("aria-label", t("gallery.saved"));
      toast("ok", t("gallery.saved"));
    } catch (error) {
      button.disabled = false;
      throw error;
    }
  });
}

function readMedia(url) {
  if (url === null || !url.startsWith("/api/")) {
    throw new Error(t("gallery.unavailable"));
  }
  return blobUrl(url.slice(4));
}

export function downloadGalleryFile(path, name) {
  return attempt(async () => {
    const url = await readMedia(path);
    const link = el("a", { href: url, download: name, hidden: true });
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
}

/** @param {{thread:string, signal:AbortSignal, reveal:(item:GalleryItem)=>void}} options */
export function openGallery({ thread, signal, reveal }) {
  const endpoint = galleryPath(thread);
  /** @type {GalleryItem[]} */
  const items = [];
  /** @type {string|null} */
  let before = null;
  let loaded = false;
  let busy = false;
  let showingPhotos = true;
  let problem = "";
  let closed = false;
  /** @type {HTMLDialogElement|null} */
  let viewer = null;
  const controller = new AbortController();
  const opener = document.activeElement;
  const urls = new Set();
  const thumbnails = new Map();
  let photoRequest = 0;

  const closeButton = el("button", { class: "icon-btn", type: "button", "aria-label": t("viewer.close"), onclick: () => dialog.close() }, icon("x"));
  const photos = el("button", { type: "button", class: "btn", onclick: () => show(true) }, t("gallery.photos"));
  const files = el("button", { type: "button", class: "btn", onclick: () => show(false) }, t("gallery.files"));
  const tabs = el("div", { class: "gallery-tabs", role: "group", "aria-label": t("gallery.title") }, photos, files);
  const rows = el("div", { class: "gallery-rows" });
  const status = el("p", { class: "muted", role: "status" });
  const more = el("button", { type: "button", class: "btn", onclick: () => void load() }, t("gallery.more"));
  const dialog = /** @type {HTMLDialogElement} */ (
    el("dialog", { class: "modal chat-gallery", "aria-label": t("gallery.title") },
      el("div", { class: "gallery-head" }, el("h2", null, t("gallery.title")), closeButton), tabs, rows, status, more)
  );

  function close() {
    if (closed) {
      return;
    }
    closed = true;
    controller.abort();
    viewer?.close();
    dialog.remove();
    signal.removeEventListener("abort", close);
    for (const url of urls) {
      URL.revokeObjectURL(url);
    }
    if (!signal.aborted && opener instanceof HTMLElement && opener.isConnected) {
      opener.focus();
    }
  }

  function show(photosOnly) {
    showingPhotos = photosOnly;
    paint();
  }

  function showFile(item, fromButton) {
    if (item.source === "page") {
      void attempt(async () => (await import("./pageframe.js")).showFull(item.source_ref, item.name, fromButton));
      return;
    }
    void downloadGalleryFile(item.download_url, item.name);
  }

  function keepMedia(path) {
    return readMedia(path).then((url) => {
      if (closed) {
        URL.revokeObjectURL(url);
        return null;
      }
      urls.add(url);
      return url;
    });
  }

  /** @param {GalleryItem} item */
  async function fullPhoto(item) {
    const request = ++photoRequest;
    let url;
    try {
      url = await keepMedia(item.view_url ?? item.thumbnail_url);
    } catch {
      if (!closed && request === photoRequest) {
        toast("error", t("gallery.unavailable"));
      }
      return;
    }
    if (url === null) {
      return;
    }
    if (closed || request !== photoRequest) {
      urls.delete(url);
      URL.revokeObjectURL(url);
      return;
    }
    const pictures = items.filter((each) => each.kind === "image");
    const at = pictures.indexOf(item);
    const step = (amount) => {
      const next = pictures[at + amount];
      if (next !== undefined) {
        viewer?.close();
        void fullPhoto(next);
      }
    };
    const arrows = el("div", { class: "gallery-actions" },
      el("button", { type: "button", class: "viewer-tool", disabled: at === 0, "aria-label": t("gallery.previous"), onclick: () => step(-1) }, "‹"),
      el("button", { type: "button", class: "viewer-tool", disabled: at === pictures.length - 1, "aria-label": t("gallery.next"), onclick: () => step(1) }, "›"));
    viewer?.close();
    const opened = openViewer({
      title: item.name,
      content: el("img", { class: "viewer-picture-image", alt: item.name, src: url }),
      page: false,
      tools: arrows,
      onClose: () => {
        if (viewer === opened) {
          viewer = null;
        }
        urls.delete(url);
        URL.revokeObjectURL(url);
      },
    });
    viewer = opened;
    opened.addEventListener("keydown", (event) => {
      if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
        event.preventDefault();
        step(event.key === "ArrowLeft" ? -1 : 1);
      }
    });
  }

  /** @param {GalleryItem} item */
  function row(item) {
    const isPhoto = item.kind === "image";
    const mark = isPhoto ? el("img", { alt: "", decoding: "async", loading: "lazy" }) : icon(item.kind === "video" ? "play" : "file");
    const open = el("button", { class: "gallery-item-open", type: "button", onclick: (event) => isPhoto ? void fullPhoto(item) : showFile(item, event.currentTarget) },
      mark, el("span", { class: "gallery-item-name" }, item.name));
    if (isPhoto && item.thumbnail_url !== null) {
      if (!thumbnails.has(item.thumbnail_url)) {
        thumbnails.set(item.thumbnail_url, keepMedia(item.thumbnail_url));
      }
      thumbnails.get(item.thumbnail_url).then((url) => {
        if (url !== null) {
          mark.setAttribute("src", url);
        }
      }, () => open.classList.add("gallery-no-picture"));
    }
    const keep = el("button", { type: "button", class: "btn ghost sm", onclick: () => save(keep, `${endpoint}/${encodeURIComponent(item.id)}/save`, {}) }, t("gallery.save"));
    return el("article", { class: "gallery-item" }, open,
      isPhoto ? null : el("span", { class: "small muted" },
        item.size === null ? dateTimeFull(item.at) : `${new Intl.NumberFormat(uiLocale()).format(item.size)} ${t("gallery.bytes")} · ${dateTimeFull(item.at)}`),
      el("div", { class: "gallery-actions" }, keep,
        el("button", { type: "button", class: "btn ghost sm", onclick: () => downloadGalleryFile(item.download_url, item.name) }, t("gallery.download")),
        el("button", { type: "button", class: "btn ghost sm", onclick: () => {
          dialog.close();
          reveal(item);
        } }, t("gallery.showInChat"))));
  }

  function paint() {
    photos.setAttribute("aria-pressed", String(showingPhotos));
    files.setAttribute("aria-pressed", String(!showingPhotos));
    const visible = items.filter((item) => (item.kind === "image") === showingPhotos);
    rows.classList.toggle("gallery-grid", showingPhotos);
    rows.replaceChildren(...visible.map(row));
    status.textContent = problem
      || (busy ? t("gallery.loading") : loaded && visible.length === 0 && before === null
        ? t(items.length === 0 ? "gallery.empty" : showingPhotos ? "gallery.noPhotos" : "gallery.noFiles") : "");
    more.hidden = before === null && problem === "";
    more.disabled = busy;
    more.textContent = t(problem ? "gallery.retry" : "gallery.more");
  }

  async function load() {
    if (closed || busy) {
      return;
    }
    busy = true;
    status.textContent = t("gallery.loading");
    more.disabled = true;
    try {
      /** @type {{items:GalleryItem[], next_before:string|null}} */
      const page = await api.get(`${endpoint}${query({ before })}`, { signal: controller.signal });
      items.push(...page.items);
      before = page.next_before;
      loaded = true;
      problem = "";
    } catch (error) {
      problem = t("gallery.couldNotLoad", { reason: error.message });
    } finally {
      busy = false;
      if (!closed) {
        paint();
      }
    }
  }

  signal.addEventListener("abort", close, { once: true });
  dialog.addEventListener("close", close, { once: true });
  document.body.append(dialog);
  dialog.showModal();
  paint();
  void load();
}

/** @type {GalleryItem|null} */
let pendingReveal = null;

/** @param {GalleryItem} item */
export function revealGalleryOnOpen(item) {
  pendingReveal = item;
}

export function takeGalleryReveal(runId) {
  if (pendingReveal?.run_id !== runId) {
    return null;
  }
  const item = pendingReveal;
  pendingReveal = null;
  return item;
}

/** @param {HTMLElement} root @param {GalleryItem} item */
export function showGalleryAnchor(root, item) {
  const selector = (id) => `[data-message="${CSS.escape(id)}"]`;
  const target = root.querySelector(selector(item.message_id))
    ?? (item.message_id.startsWith("e:") ? root.querySelector(selector(`r:${item.run_id}`)) : null);
  if (target === null) {
    return false;
  }
  target.scrollIntoView({ block: "center" });
  target.classList.add("find-hit");
  setTimeout(() => target.classList.remove("find-hit"), 2400);
  return true;
}
