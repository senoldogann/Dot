// The words of a saved output (item 2867): what a row of the Saved list says under its title. Pure, so that a test holds
// them.

import { t } from "./i18n.js";

/** What a row says under the title of `output`: the revision it is at and when it changed (`when`). */
export function savedMeta(output, when) {
  return t("views.saved.meta", { number: output.revision, when });
}
