// The context meter of a run's composer (item 222): a ring of how much of the context a run's last step filled, and on a
// click what that is: the tokens the step sent the model against the context every model has (item 2729), and the point
// past which Dot summarizes the older part of the run. The run's scaffold event gives both, each step's assistant event
// what its prompt held; nothing is asked of the model.

import { compact, el, svg } from "./dom.js";
import { anchoredPopover } from "./popover.js";
import { t, uiLocale } from "./i18n.js";

// Past this share of the budget the ring says the run is near its next summary.
const NEAR_SHARE = 0.8;

/** A count written the way the interface's language writes numbers. */
function number(value) {
  return value.toLocaleString(uiLocale());
}

/**
 * The meter for the composer whose box is `frame` (where its panel opens). Returns `element` (a button, hidden until the
 * meter knows the context and a step's prompt), `setBudget({ contextTokens, summariseAt })` (the scaffold event's:
 * the context, and the prompt past which the run summarizes, which a run of before item 250 names none of),
 * `setUsed(tokens)` (what a step sent) and `dispose()`.
 */
export function createContextMeter({ frame }) {
  let budget = null;
  let summariseAt = null;
  let used = null;
  const fill = svg("circle", { class: "context-ring-fill", cx: "9", cy: "9", r: "7", pathLength: "100", "stroke-dasharray": "0 100" });
  const ring = svg(
    "svg",
    { class: "context-ring", viewBox: "0 0 18 18", "aria-hidden": "true" },
    svg("circle", { class: "context-ring-track", cx: "9", cy: "9", r: "7", pathLength: "100" }),
    fill,
  );
  const element = el("button", { class: "context-meter", type: "button", hidden: true }, ring);
  // The popover opens and closes on the button's click itself.
  const popover = anchoredPopover({ anchor: element, frame, label: t("contextmeter.chatSize"), build });

  function percent() {
    return Math.round((used / budget) * 100);
  }

  function build() {
    return [
      el(
        "div",
        { class: "context-meter-head" },
        el("span", { class: "context-meter-title" }, t("contextmeter.chatSize")),
        el("span", { class: "context-meter-figure" }, `${percent()}% · ${compact(used)} / ${compact(budget)}`),
      ),
      el(
        "p",
        { class: "context-meter-text" },
        summariseAt === null
          ? t("contextmeter.lastStepUsedPastBudget", { used: number(used), budget: number(budget) })
          : t("contextmeter.lastStepUsedPastSummarise", { used: number(used), summariseAt: number(summariseAt), budget: number(budget) }),
      ),
    ];
  }

  function paint() {
    if (budget === null || used === null) {
      element.hidden = true;
      return;
    }
    const share = used / budget;
    element.hidden = false;
    fill.setAttribute("stroke-dasharray", `${Math.min(100, Math.round(share * 100))} 100`);
    element.dataset.level = share >= 1 ? "full" : share >= NEAR_SHARE ? "near" : "room";
    const words = t("contextmeter.chatSizePercentUsedCompact", { percent: percent(), compact: compact(used), compact2: compact(budget) });
    element.setAttribute("aria-label", words);
    element.title = words;
    if (popover.isOpen()) {
      popover.repaint();
    }
  }

  return {
    element,
    setBudget({ contextTokens, summariseAt: summariseTokens }) {
      budget = contextTokens;
      summariseAt = summariseTokens;
      paint();
    },
    setUsed(tokens) {
      used = tokens;
      paint();
    },
    dispose() {
      popover.dispose();
    },
  };
}
