// Watch (item 1264): the Mac's screen, live, whether a task works or not. The daemon sends the main display as H.264
// (`GET /api/screen/live`, dotagent/desktop/live.py) and the browser's own decoder (WebCodecs) draws it, in HD and at
// up to 60 frames a second. Nothing is captured while no page watches: the stream stops when this page closes or goes
// out of sight, and starts again when it is back.

import { approvalCard, fromRecord } from "../approvals.js";
import { el } from "../dom.js";
import { dotName } from "../face.js";
import { t } from "../i18n.js";
import { icon } from "../icons.js";
import { createAskBanner } from "../livebanner.js";
import { pageHead } from "../panels.js";
import { createScreenWatch } from "../screenwatch.js";
import { getSnapshot, onChange, refresh } from "../state.js";

export function mount(root) {
  const canvas = el("canvas", { class: "watch-screen", "aria-label": t("watch.screen") });
  const status = el("p", { class: "watch-status hint", role: "status" });
  const retry = el("button", { class: "btn sm", type: "button", hidden: true, onclick: () => void watch.start() }, t("watch.retry"));
  const full = el(
    "button",
    {
      class: "btn ghost sm icon-only",
      type: "button",
      title: t("watch.fullScreen"),
      "aria-label": t("watch.fullScreen"),
      hidden: !document.fullscreenEnabled,
      onclick: () => void canvas.requestFullscreen().catch(() => undefined),
    },
    icon("maximize"),
  );
  // A question or a hand-off of Dot's says so over the screen, and a tap opens its card over it (item 2936).
  const banner = createAskBanner({ onOpen: openCard });
  const stage = el("div", { class: "watch-stage" }, canvas, banner.element, el("div", { class: "watch-foot" }, status, retry));
  root.append(pageHead(t("watch.title"), t("watch.about"), full), stage);

  let disposed = false;
  /** The card's dialog while one is open, closed with the page so that it never stays over the next view. */
  let openDialog = null;

  /** The card of `record` in a dialog over the screen, which goes on behind it; it closes once the card is answered. */
  function openCard(record) {
    const card = approvalCard({
      approval: fromRecord(record),
      heading: null,
      onSettled: () => {
        dialog.close();
        void refresh().catch(() => undefined);
      },
      leftNote: "",
      onUseHere: null,
      actor: dotName(),
    });
    const close = el("button", { class: "btn ghost sm", type: "button", onclick: () => dialog.close() }, t("watch.askClose"));
    const dialog = el("dialog", { class: "watch-ask-card", "aria-label": t("watch.dotNeedsYou") }, card.node, close);
    dialog.addEventListener("close", () => {
      dialog.remove();
      openDialog = openDialog === dialog ? null : openDialog;
    });
    openDialog?.close();
    openDialog = dialog;
    document.body.append(dialog);
    dialog.showModal();
  }

  function say(text, canRetry) {
    if (disposed) {
      return;
    }
    status.textContent = text;
    status.hidden = text === "";
    retry.hidden = !canRetry;
  }

  const watch = createScreenWatch({ canvas, say });

  // A page out of sight sends nothing: the stream stops, and starts again once the page is back.
  function onVisibility() {
    if (document.visibilityState === "hidden") {
      watch.stop();
      say(t("watch.paused"), false);
    } else if (!watch.running()) {
      void watch.start();
    }
  }
  document.addEventListener("visibilitychange", onVisibility);
  const stopAsks = onChange(() => banner.update(getSnapshot().approvals));
  banner.update(getSnapshot().approvals);
  void watch.start();
  return () => {
    disposed = true;
    openDialog?.close();
    stopAsks();
    document.removeEventListener("visibilitychange", onVisibility);
    watch.stop();
  };
}
