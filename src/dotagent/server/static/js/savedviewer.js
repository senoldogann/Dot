// A saved output in the viewer (item 2868): the page of its current revision, full screen in the viewer of pages (the
// sandboxed frame of pageframe.js, zoom and all), with a picker of its revisions in the head. Picking an earlier one
// opens it in place; Restore publishes it as the new current revision, naming the revision the owner saw as current, so
// that a change made meanwhile is told and not overwritten.

import { ApiError, api } from "./api.js";
import { ago, el } from "./dom.js";
import { t } from "./i18n.js";
import { showFull } from "./pageframe.js";
import { forgetSaved } from "./savedstate.js";
import { restorable, revisionLabel } from "./savedwords.js";
import { attempt, toast } from "./ui.js";

/**
 * Open the saved output `output` (a row of `GET /api/saved`). `opener` takes the focus back when the viewer closes;
 * `onChanged()` runs after a restore, for the list to read again.
 */
export async function openSaved(output, opener, onChanged) {
  const path = `/saved/${encodeURIComponent(output.id)}`;
  let detail = await api.get(path);
  let current = detail.output.revision;
  const picker = el("select", { class: "saved-picker", "aria-label": t("views.saved.revision") });
  const restore = el("button", { class: "viewer-tool saved-restore", type: "button", title: t("views.saved.restoreHint") }, t("views.saved.restore"));
  /** @type {(pageId: string) => void} shows another revision's page in the viewer's frame, once the viewer is open */
  let show = () => undefined;

  const revision = (number) => detail.revisions.find((candidate) => candidate.revision === number);
  const picked = () => Number(picker.value);

  /** The picker lists the revisions as `detail` has them, the current one picked. */
  function fill() {
    current = detail.output.revision;
    picker.replaceChildren(
      ...detail.revisions.map((candidate) => {
        const option = el("option", null, revisionLabel(candidate, current, ago(candidate.created_at)));
        option.value = String(candidate.revision);
        return option;
      }),
    );
    picker.value = String(current);
    restore.hidden = !restorable(picked(), current);
  }

  picker.addEventListener("change", () => {
    restore.hidden = !restorable(picked(), current);
    show(revision(picked()).page_id);
  });

  restore.addEventListener("click", () => {
    void attempt(async () => {
      try {
        detail = await api.post(`${path}/restore`, { revision: picked(), expected_revision: current });
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 409)) {
          throw error;
        }
        // Another change came in since the viewer read the output: show it as it is now, restore nothing.
        detail = await api.get(path);
        fill();
        show(detail.output.page_id);
        toast("error", t("views.saved.changedMeanwhile"));
        onChanged();
        return;
      }
      fill();
      show(detail.output.page_id);
      forgetSaved();
      toast("ok", t("views.saved.restoredAs", { number: detail.output.revision }));
      onChanged();
    });
  });

  fill();
  showFull(detail.output.page_id, detail.output.title, opener, (open) => {
    show = open;
    return el("div", { class: "saved-tools" }, picker, restore);
  });
}
