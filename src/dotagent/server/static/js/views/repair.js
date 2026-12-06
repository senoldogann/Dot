// Settings › Problems (items 919-921, its look item 932; the repairing agent left with item 2727, only the look stays):
// what Dot's record shows going wrong again and again, for the owner to read at a glance. An overview leads (when the
// daily look is, when Dot last looked, how many problems are open and how many are earlier ones), then Look now, which
// reads the record at once and changes nothing; then the open problems, the most seen first, a few and the rest a click
// away, each with the lines of its evidence, and the earlier ones, settled or let go, folded. A problem's words are the
// book's, its placeholders (`<n>`, `<quoted>`) read as words. When the daily look is, is `[repair] time` in the config file.

import { api } from "../api.js";
import { ago, el } from "../dom.js";
import { icon } from "../icons.js";
import { emptyPanel, errorPanel, loadingPanel, setCard, setRow, setSection } from "../panels.js";
import { attempt, toast } from "../ui.js";
import { t } from "../i18n.js";

// The problems shown before "Show all".
const NEXT_SHOWN = 5;
// The longest a problem's words are shown on its row; whole on a hover.
const TITLE_CHARS = 110;
// The book's placeholders, as words.
const PLACEHOLDERS = [
  [/<n>/g, "…"],
  [/<quoted>/g, "“…”"],
  [/<path>/g, "a path"],
  [/<url>/g, "a link"],
  [/<id>/g, "…"],
];

/** A problem's words as the owner reads them: the book's placeholders as words, cut to `TITLE_CHARS`. */
function readable(title) {
  let text = title;
  for (const [pattern, words] of PLACEHOLDERS) {
    text = text.replace(pattern, words);
  }
  return text.length > TITLE_CHARS ? `${text.slice(0, TITLE_CHARS - 1).trimEnd()}…` : text;
}

/** A note of a line, the whole of it a click away when it is longer. */
function note(text) {
  if (text === "") {
    return null;
  }
  return el("details", { class: "repair-note" }, el("summary", null, text), el("p", null, text));
}

/** The lines of what showed the problem, a click away; nothing when there are none. */
function evidence(lines) {
  if (lines.length === 0) {
    return null;
  }
  return el(
    "details",
    { class: "repair-evidence" },
    el("summary", null, t("views.repair.evidence")),
    el("ul", null, lines.map((line) => el("li", { class: "mono" }, line))),
  );
}

/** A tile of the overview: what it counts, its number or word, and a line under it. */
function tile(label, value, sub) {
  return el(
    "div",
    { class: "stat-tile" },
    el("div", { class: "stat-label" }, label),
    el("div", { class: "stat-figure" }, el("span", { class: "stat-value" }, value)),
    sub === "" ? null : el("div", { class: "stat-sub", title: sub }, sub),
  );
}

/** The overview: when the daily look is, when Dot last looked, and the problems open and earlier. */
function overview(view, open, earlier) {
  const on = view.time !== "off";
  const tiles = setCard(
    tile(t("views.repair.dailyLook"), on ? view.time : t("views.repair.off"), on ? t("views.repair.dotReadsItsRecordAt") : t("views.repair.turnItOnBySetting")),
    tile(t("views.repair.lastLook"), view.looked_at === null ? t("views.repair.notYet") : ago(view.looked_at), ""),
    tile(t("views.repair.open"), String(open.length), t("views.repair.seenLeastTimesOrMore", { least: view.least_seen })),
    tile(t("views.repair.earlier"), String(earlier.length), t("views.repair.settledOrLetGo")),
  );
  tiles.classList.add("stat-card");
  tiles.setAttribute("role", "group");
  tiles.setAttribute("aria-label", t("views.repair.overview"));
  return tiles;
}

/** The row of a problem: its words, how often and how lately it was seen, its note and its evidence. */
function problemRow(problem) {
  const lines = [note(problem.note), evidence(problem.evidence)].filter((line) => line !== null);
  return setRow({
    title: el("span", { class: "repair-title", title: problem.title }, readable(problem.title)),
    lead: t("views.repair.replaceSeenCountLastAgo", { replace: problem.kind.replace("_", " "), count: problem.count, ago: ago(problem.last_at) }),
    body: lines.length === 0 ? null : el("div", null, ...lines),
  });
}

export function mount(root, ctx) {
  let disposed = false;
  let view = null;
  let showAll = false;
  let looking = false;
  const holder = el("div", { class: "stack" }, loadingPanel());

  async function lookNow() {
    looking = true;
    paint();
    await attempt(async () => {
      view = await api.post("/repair/look", {});
      toast("ok", t("views.repair.lookedCountOpen", { count: view.problems.filter((problem) => problem.open).length }));
    });
    looking = false;
    if (!disposed) {
      paint();
    }
  }

  function lookRow() {
    return setCard(
      setRow({
        title: t("views.repair.lookAtTheRecord"),
        lead: t("views.repair.dotReadsItsRecordNow"),
        control: el("button", { class: "btn sm", type: "button", disabled: looking, onclick: lookNow }, icon("search"), looking ? t("views.repair.looking") : t("views.repair.lookNow")),
      }),
    );
  }

  function openProblems(open) {
    if (open.length === 0) {
      return emptyPanel("check", t("views.repair.nothingOpen"), t("views.repair.dotHasFoundNothingGoing"));
    }
    const shown = showAll ? open : open.slice(0, NEXT_SHOWN);
    const card = setCard(...shown.map(problemRow));
    if (open.length <= NEXT_SHOWN) {
      return card;
    }
    const more = el(
      "button",
      {
        class: "btn sm repair-more",
        type: "button",
        onclick: () => {
          showAll = !showAll;
          paint();
        },
      },
      showAll ? t("views.repair.showFewer") : t("views.repair.showAllLength", { length: open.length }),
    );
    return el("div", { class: "stack" }, card, more);
  }

  function paint() {
    const open = view.problems.filter((problem) => problem.open);
    const earlier = view.problems.filter((problem) => !problem.open);
    holder.replaceChildren(
      el(
        "div",
        { class: "set-sections", role: "region", "aria-label": t("views.repair.problems") },
        overview(view, open, earlier),
        lookRow(),
        setSection({ title: t("views.repair.openProblems"), lead: t("views.repair.whatDotSRecordShows"), body: openProblems(open) }),
        earlier.length === 0
          ? null
          : setSection({
              title: t("views.repair.earlier"),
              body: el("details", { class: "repair-closed" }, el("summary", null, t("views.repair.lengthEarlierSettledOrLet", { length: earlier.length })), setCard(...earlier.map(problemRow))),
            }),
      ),
    );
  }

  async function load() {
    try {
      view = await api.get("/repair");
    } catch (error) {
      if (!disposed) {
        holder.replaceChildren(errorPanel(error, () => attempt(load)));
      }
      return;
    }
    if (!disposed) {
      paint();
    }
  }

  ctx.head.setLead(t("views.repair.dotReadsItsOwnRecord"));
  root.append(holder);
  attempt(load);
  return () => {
    disposed = true;
  };
}
