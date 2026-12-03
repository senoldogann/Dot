// The mark of a feature that `docs/maturity.md` lists as experimental (item 2492): one not yet proven by a real run of
// the owner's own Dot. It stands beside the feature's name where the feature is switched on or offered, as Dot Next's
// `ExperimentalBadge` does on the phone.

import { el } from "./dom.js";
import { t } from "./i18n.js";

/** The small "Experimental" badge, its tooltip saying what the word means here. */
export function experimentalBadge() {
  return el("span", { class: "badge b-warn experimental-badge", title: t("experimental.title"), "data-experimental": "" }, t("experimental.label"));
}
