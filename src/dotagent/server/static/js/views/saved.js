// Saved (item 2867): the pages the owner saved from a chat, the pinned ones on top and then the latest, searched by title.
// A row opens the saved output in the viewer of pages with its revisions (savedviewer.js): when Dot shows a page again
// under a saved title in its chat, it becomes the output's next revision, and an earlier one can be restored. Pin keeps a
// row on top, Remove takes one out with all its revisions; deleting the chat it came from takes it out too.

import { api, blobUrl, query, sharedGet } from "../api.js";
import { ago, clip, el } from "../dom.js";
import { downloadGalleryFile } from "../gallery.js";
import { icon } from "../icons.js";
import { emptyPanel, errorPanel, loadingPanel, pageHead } from "../panels.js";
import { forgetSaved } from "../savedstate.js";
import { openSaved } from "../savedviewer.js";
import { openViewer } from "../viewer.js";
import { savedMeta } from "../savedwords.js";
import { t } from "../i18n.js";
import { attempt, confirmDialog, toast } from "../ui.js";

// A search waits for the typing to rest this long, so that each key does not ask the daemon.
const TYPING_MS = 200;
// The longest chat name a row shows.
const CHAT_NAME_CHARS = 40;

export function mount(root) {
  const search = el("input", { class: "input saved-search", type: "search", placeholder: t("views.saved.search"), "aria-label": t("views.saved.search") });
  const list = el("div", { class: "saved-list" }, loadingPanel());
  root.append(pageHead(t("views.saved.title"), t("views.saved.about")), el("div", { class: "saved-bar" }, search), list);

  let disposed = false;
  let asked = 0;
  let typing = 0;
  /** @type {Map<string, { title: string, latest_run_id: string }>} the chats a row names, by id */
  let chats = new Map();

  async function readChats() {
    try {
      const threads = await sharedGet("/threads");
      chats = new Map(threads.map((chat) => [chat.id, chat]));
    } catch {
      // A row without its chat's name still opens.
    }
  }

  function row(output) {
    const open = el("button", { class: "saved-open", type: "button" }, el("span", { class: "row-title" }, output.title));
    open.addEventListener("click", () => {
      if (output.kind === "image") {
        void attempt(async () => {
          const url = await blobUrl(`/saved/${encodeURIComponent(output.id)}/image`);
          openViewer({ title: output.title, page: false, content: el("img", { class: "viewer-picture-image", alt: output.title, src: url }),
            onClose: () => { URL.revokeObjectURL(url); open.focus(); } });
        });
      } else if (output.kind === "file" || output.kind === "video") {
        void downloadGalleryFile(`/api/saved/${encodeURIComponent(output.id)}/file`, output.title);
      } else {
        void attempt(() => openSaved(output, open, () => void load()));
      }
    });
    const chat = chats.get(output.thread_id);
    const from =
      chat === undefined
        ? null
        : el("a", { class: "saved-chat", href: `#/runs/${encodeURIComponent(chat.latest_run_id)}` }, t("views.saved.fromChat", { title: clip(chat.title, CHAT_NAME_CHARS) }));
    const pinned = output.pinned_at !== null;
    const pin = el(
      "button",
      { class: "icon-btn", type: "button", "aria-pressed": String(pinned), title: pinned ? t("views.saved.unpin") : t("views.saved.pin"), "aria-label": pinned ? t("views.saved.unpin") : t("views.saved.pin") },
      icon(pinned ? "pinOff" : "pin"),
    );
    pin.addEventListener("click", () => void attempt(async () => {
      await api.patch(`/saved/${encodeURIComponent(output.id)}`, { pinned: !pinned });
      await load();
    }));
    const remove = el("button", { class: "icon-btn", type: "button", title: t("views.saved.remove"), "aria-label": t("views.saved.remove") }, icon("trash"));
    remove.addEventListener("click", () => void attempt(async () => {
      const confirmed = await confirmDialog({
        title: t("views.saved.removeTitle", { title: clip(output.title, CHAT_NAME_CHARS) }),
        message: t("views.saved.removeLine"),
        confirmLabel: t("views.saved.remove"),
        danger: true,
        focusCancel: true,
      });
      if (!confirmed) {
        return;
      }
      await api.del(`/saved/${encodeURIComponent(output.id)}`);
      forgetSaved();
      toast("ok", t("views.saved.removed"));
      await load();
    }));
    return el(
      "div",
      { class: "list-row saved-row", "data-pinned": String(pinned) },
      el("div", { class: "row-main" }, open, el("div", { class: "row-meta" }, el("span", null, savedMeta(output, ago(output.updated_at))), from)),
      el("div", { class: "row-actions" }, pin, remove),
    );
  }

  async function load() {
    const mine = ++asked;
    const words = search.value.trim();
    try {
      const [rows] = await Promise.all([api.get(`/saved${query({ q: words })}`), readChats()]);
      if (disposed || mine !== asked) {
        return;
      }
      if (rows.length === 0) {
        list.replaceChildren(words === "" ? emptyPanel("bookmark", t("views.saved.emptyTitle"), t("views.saved.emptyLine")) : emptyPanel("search", t("views.saved.noMatchTitle"), ""));
        return;
      }
      list.replaceChildren(el("div", { class: "card saved-card" }, rows.map(row)));
    } catch (error) {
      if (!disposed && mine === asked) {
        list.replaceChildren(errorPanel(error, () => void load()));
      }
    }
  }

  search.addEventListener("input", () => {
    clearTimeout(typing);
    typing = setTimeout(() => void load(), TYPING_MS);
  });
  void load();
  return () => {
    disposed = true;
    clearTimeout(typing);
  };
}
