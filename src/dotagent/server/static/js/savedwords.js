// The words of a saved output (item 2867): how a revision is named in the viewer's picker and what a row of the Saved
// list says under its title. Pure, so that a test holds them.

import { t } from "./i18n.js";

// Each way a revision came to be (`source` of dotagent/store/models.py's SavedRevision).
const SOURCE_WORDS = {
  save: "views.saved.revisionSave",
  update: "views.saved.revisionUpdate",
  restore: "views.saved.revisionRestore",
};

/**
 * What the picker says of `revision` (`{ revision, source }`): its number, how it came to be and `when`; the current
 * revision (number `current`) says so.
 */
export function revisionLabel(revision, current, when) {
  const label = t(SOURCE_WORDS[revision.source] ?? SOURCE_WORDS.save, { number: revision.revision, when });
  return revision.revision === current ? t("views.saved.current", { label }) : label;
}

/** What a row says under the title of `output`: the revision it is at and when it changed (`when`). */
export function savedMeta(output, when) {
  return t("views.saved.meta", { number: output.revision, when });
}

/** Whether restoring the revision `picked` does anything: only an earlier one is published as a new current one. */
export function restorable(picked, current) {
  return picked !== current;
}
