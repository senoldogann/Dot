import { experimentalBadge } from "./experimental.js";
import { el, svg } from "./dom.js";
import { t } from "./i18n.js";

/** @typedef {{name: string, values: number[]}} Series */
/** @typedef {{kind: "chart", title: string, chart_type: "line"|"bar"|"area"|"pie"|"scatter", x: (string|number)[], series: Series[], x_label: string|null, y_label: string|null, unit: string|null}} Chart */
/** @typedef {{name: string, detail: string|null}} LegendEntry */

// The plot is drawn in the card's own pixels, not scaled from a fixed viewBox, so an axis label stays the size of the
// UI's smallest text at every width: 736 px wide on a Mac, about 318 on a phone.
const FALLBACK_WIDTH = 480;
const MIN_WIDTH = 220;
const HEIGHT = 260;
const SMALL_HEIGHT = 200;
// The top, right and bottom of the plot, and the gap between a y tick's label and its line. The left room is the
// widest y label, measured in the UI's own font: a fixed gutter clipped "1.234M" at 11 px and worse at 13.
const RIGHT = 12;
const TOP = 16;
const BOTTOM = 30;
const SIDE = 6;
const TICK_GAP = 8;
// A canvas and the SVG can round a word a pixel or two differently; this is the margin the label's left edge keeps.
const GUTTER_PAD = 8;
// The series hues of the chart palette (themes.css `--chart-1` to `--chart-8`), in their order.
const HUES = 8;
// A bar takes at most this much of its slot, so three bars do not become three walls.
const BAR_SPREAD = 0.72;
const BAR_MOST = 72;
const TICK_INTERVALS = 4;
// The steps an axis counts by: 1, 2, 5 and 10 of a power of ten, rounded to the nearest of them.
const NICE = [1, 2, 5, 10];
const LABEL_CHARS = 14;
// Past this many points a line's dots become a band: the marks stay, without their dots, for the values on hover.
const DENSE_POINTS = 24;
const MAX_X_LABELS = 8;
const NUMBER = new Intl.NumberFormat(undefined, { maximumSignificantDigits: 4, notation: "compact" });
const PERCENT = new Intl.NumberFormat(undefined, { style: "percent", maximumFractionDigits: 0 });

/** @param {number} index */
function color(index) {
  return `chat-mark-${index % HUES}`;
}

/** @param {number} value */
function numberLabel(value) {
  return NUMBER.format(value);
}

// A canvas measures the y labels in the font the chart draws them with, so the gutter fits the number and the locale
// rather than one width for every label.
const MEASURE = typeof document === "undefined" ? null : document.createElement("canvas").getContext("2d");
let measuredFont = "";

/** @param {string} text @returns {number} */
function textWidth(text) {
  const root = getComputedStyle(document.documentElement);
  const size = root.getPropertyValue("--text-2xs").trim() || "11px";
  const family = root.getPropertyValue("--font").trim() || "sans-serif";
  const font = `${size} ${family}`;
  if (MEASURE === null) {
    return text.length * (Number.parseFloat(size) || 11) * 0.6;
  }
  if (font !== measuredFont) {
    MEASURE.font = font;
    measuredFont = font;
  }
  return MEASURE.measureText(text).width;
}

/**
 * The labels of `values`. A compact label rounds, so a narrow range of large values (1,234,560 to 1,234,568) would
 * read the same "1.235M" on every tick; then the labels keep as many digits as the smallest gap needs.
 * @param {number[]} values @returns {string[]}
 */
function valueLabels(values) {
  const compacted = values.map(numberLabel);
  if (new Set(compacted).size === compacted.length) {
    return compacted;
  }
  const gaps = values.slice(1).map((value, index) => value - values[index]);
  const gap = gaps.length > 0 ? Math.min(...gaps) : 1;
  const decimals = gap > 0 ? Math.max(0, Math.min(6, -Math.floor(Math.log10(gap)))) : 0;
  const full = new Intl.NumberFormat(undefined, { maximumFractionDigits: decimals });
  return values.map((value) => full.format(value));
}

/** @param {number} low @param {number} tick @param {number} count @returns {string[]} */
function axisLabels(low, tick, count) {
  return valueLabels(Array.from({ length: count + 1 }, (_, index) => low + tick * index));
}

// A chart's y gutter is measured from its labels, so a type scale or a type face that widens them must draw it again
// (item 2672). One hidden label, in the chart's own font, tells every chart on the page when its size changes.
const TYPE_REDRAWS = new Set();
/** @type {HTMLElement | null} */
let typeProbe = null;

/** How many charts follow the type size now. */
export function typeFollowers() {
  return TYPE_REDRAWS.size;
}

/** Follow the type size with `redraw`; returns what stops it.
 * @param {() => void} redraw */
function followType(redraw) {
  TYPE_REDRAWS.add(redraw);
  const unfollow = () => {
    TYPE_REDRAWS.delete(redraw);
  };
  if (typeProbe !== null || typeof ResizeObserver !== "function") {
    return unfollow;
  }
  typeProbe = el("span", { "aria-hidden": "true" }, "1,234,560");
  Object.assign(typeProbe.style, {
    position: "absolute",
    left: "-9999px",
    top: "0",
    visibility: "hidden",
    whiteSpace: "pre",
    fontSize: "var(--text-2xs)",
    fontFamily: "var(--font)",
  });
  document.body.append(typeProbe);
  new ResizeObserver(() => {
    for (const again of TYPE_REDRAWS) {
      again();
    }
  }).observe(typeProbe);
  return unfollow;
}

/** @param {string | number} value */
function label(value) {
  return typeof value === "number" ? numberLabel(value) : value;
}

/** @param {string} text */
function compact(text) {
  return text.length > LABEL_CHARS ? `${text.slice(0, LABEL_CHARS - 1)}…` : text;
}

/**
 * The step an axis of `range` counts by, so that its ticks read 0, 5, 10 rather than 4.84 or 11: 1, 2, 5 or 10 of the
 * power of ten of the range over four intervals, the nearest to it.
 * @param {number} range
 */
function niceStep(range) {
  if (!(range > 0) || !Number.isFinite(range)) {
    return 1;
  }
  const power = 10 ** Math.floor(Math.log10(range));
  const fraction = range / power;
  const step = NICE.find((candidate) => fraction <= candidate * 1.4) ?? 10;
  return step * power;
}

/** @param {Chart} card @param {number} width @param {number} height @returns {SVGElement[]} */
function pie(card, width, height) {
  const values = card.series[0].values;
  const total = values.reduce((sum, value) => sum + value, 0);
  const cx = width / 2;
  const cy = height / 2;
  const outer = Math.max(30, Math.min(width * 0.26, height * 0.38));
  const inner = outer * 0.62;
  const radius = (outer + inner) / 2;
  const circumference = 2 * Math.PI * radius;
  /** @type {SVGElement[]} */
  const segments = [];
  let offset = 0;
  values.forEach((value, index) => {
    const length = total === 0 ? 0 : (value / total) * circumference;
    if (value > 0) {
      segments.push(
        svg(
          "circle",
          {
            class: color(index),
            cx,
            cy,
            r: radius,
            fill: "none",
            "stroke-width": outer - inner,
            "stroke-dasharray": `${length} ${circumference}`,
            "stroke-dashoffset": -offset,
            transform: `rotate(-90 ${cx} ${cy})`,
          },
          svg("title", null, `${card.x[index]}: ${numberLabel(value)}`),
        ),
      );
    }
    offset += length;
  });
  return segments;
}

/** @param {Chart} card @param {number} width @param {number} height @returns {SVGElement[]} */
function cartesian(card, width, height) {
  const filled = card.chart_type === "bar" || card.chart_type === "area";
  const values = card.series.flatMap((entry) => entry.values);
  let min = Math.min(...values, ...(filled ? [0] : []));
  let max = Math.max(...values, ...(filled ? [0] : []));
  if (min === max) {
    min -= 1;
    max += 1;
  }
  // The axis counts by a step that reads whole (5 visits, 20%), and the plot's bounds are that step's own: a bar chart
  // is drawn from zero, so its bars start on the bottom line rather than at a padding below it.
  const tick = niceStep((max - min) / TICK_INTERVALS);
  const low = Math.floor(min / tick) * tick;
  const high = Math.ceil(max / tick) * tick;
  const count = Math.max(1, Math.round((high - low) / tick));
  const yLabels = axisLabels(low, tick, count);
  const left = Math.ceil(Math.max(...yLabels.map(textWidth))) + TICK_GAP + GUTTER_PAD;
  const plotWidth = width - left - RIGHT;
  const plotHeight = height - TOP - BOTTOM;
  /** @param {number} value */
  const y = (value) => TOP + plotHeight * (1 - (value - low) / (high - low));
  const baseline = Math.min(TOP + plotHeight, Math.max(TOP, y(0)));
  const coordinates = card.chart_type === "scatter" ? card.x.map(Number) : [];
  const first = coordinates.length > 0 ? Math.min(...coordinates) : 0;
  const last = coordinates.length > 0 ? Math.max(...coordinates) : 0;
  const step = plotWidth / card.x.length;
  /** @param {number} value */
  const xPosition = (value) => {
    if (first === last) {
      return left + plotWidth / 2;
    }
    return left + SIDE + (plotWidth - 2 * SIDE) * ((value - first) / (last - first));
  };
  /** @param {number} index */
  const x = (index) => (card.chart_type === "scatter" ? xPosition(coordinates[index]) : left + step * (index + 0.5));

  /** @type {SVGElement[]} */
  const yTicks = [];
  for (let index = 0; index <= count; index += 1) {
    const value = low + tick * index;
    yTicks.push(
      svg(
        "g",
        null,
        svg("line", { class: "chat-chart-grid", x1: left, x2: width - RIGHT, y1: y(value), y2: y(value) }),
        svg("text", { class: "chat-chart-tick", x: left - TICK_GAP, y: y(value) + 4, "text-anchor": "end" }, yLabels[index]),
      ),
    );
  }

  // A scatter's x labels are its distinct values in order, each at its own coordinate, not one label per point in the
  // order the points were written (item 2672).
  const unique = card.chart_type === "scatter" ? [...new Set(coordinates)].sort((a, b) => a - b) : [];
  const uniqueLabels = card.chart_type === "scatter" ? valueLabels(unique) : [];
  /** @type {{text: string, full: string, x: number}[]} */
  const marks =
    card.chart_type === "scatter"
      ? unique.map((value, index) => {
          const full = uniqueLabels[index];
          return { text: compact(full), full, x: xPosition(value) };
        })
      : card.x.map((value, index) => {
          const full = label(value);
          return { text: compact(full), full, x: x(index) };
        });
  const widest = Math.min(120, Math.max(1, ...marks.map((mark) => mark.text.length)) * 6.4);
  const room = Math.max(1, Math.min(MAX_X_LABELS, Math.floor(plotWidth / (widest + 14))));
  const every = Math.ceil(marks.length / room);
  /** @type {SVGElement[]} */
  const xTicks = [];
  marks.forEach((mark, index) => {
    if (index % every !== 0) {
      return;
    }
    const anchor = mark.x < left + 24 ? "start" : mark.x > width - RIGHT - 24 ? "end" : "middle";
    const node = svg("text", { class: "chat-chart-tick", x: mark.x, y: height - 8, "text-anchor": anchor }, mark.text);
    if (mark.full !== mark.text) {
      node.append(svg("title", null, mark.full));
    }
    xTicks.push(node);
  });

  const barGroup = Math.min(step * BAR_SPREAD, BAR_MOST);
  const barWidth = Math.max(2, barGroup / card.series.length);
  const series = card.series.map(({ name, values: points }, index) => {
    const group = svg("g", { class: color(index) });
    if (card.chart_type === "line" || card.chart_type === "area") {
      const positions = points.map((value, at) => `${x(at)},${y(value)}`);
      if (card.chart_type === "area") {
        group.append(
          svg("polygon", {
            class: "chat-chart-area",
            points: [`${x(0)},${baseline}`, ...positions, `${x(points.length - 1)},${baseline}`].join(" "),
          }),
        );
      }
      group.append(
        svg("polyline", {
          fill: "none",
          "stroke-width": 2,
          "stroke-linecap": "round",
          "stroke-linejoin": "round",
          points: positions.join(" "),
        }),
      );
    }
    const dots = card.chart_type === "bar" || card.chart_type === "scatter" || points.length <= DENSE_POINTS;
    points.forEach((value, at) => {
      /** @type {SVGElement} */
      let mark;
      if (card.chart_type === "bar") {
        mark = svg("rect", {
          x: x(at) - barGroup / 2 + barWidth * index,
          y: Math.min(y(0), y(value)),
          width: barWidth,
          height: Math.max(1, Math.abs(y(0) - y(value))),
          rx: Math.min(2, barWidth / 3),
        });
      } else {
        // Past a few dozen points a line has no dots, but each value keeps a mark wide enough for the pointer.
        mark = svg("circle", {
          cx: x(at),
          cy: y(value),
          r: dots ? 3 : 8,
          fill: dots ? undefined : "transparent",
          stroke: dots ? undefined : "none",
        });
      }
      mark.append(svg("title", null, `${name} · ${card.x[at]}: ${value}${card.unit === null ? "" : ` ${card.unit}`}`));
      group.append(mark);
    });
    return group;
  });
  return [...yTicks, ...series, ...xTicks];
}

/** @param {Chart} card @returns {HTMLElement} */
function legend(card) {
  const isPie = card.chart_type === "pie";
  const values = isPie ? card.series[0].values : [];
  const total = values.reduce((sum, value) => sum + value, 0);
  /** @type {LegendEntry[]} */
  const entries = isPie
    ? card.x.map((value, index) => ({
        name: String(value),
        detail: `${numberLabel(values[index])} · ${total === 0 ? "0%" : PERCENT.format(values[index] / total)}`,
      }))
    : card.series.map((series) => ({ name: series.name, detail: null }));
  return el(
    "ul",
    { class: "chat-chart-legend" },
    entries.map((entry, index) =>
      el(
        "li",
        null,
        el("span", { class: `${color(index)} chat-chart-key`, "aria-hidden": "true" }),
        el("span", { class: "chat-chart-name" }, entry.name),
        entry.detail === null ? null : el("span", { class: "chat-chart-value" }, entry.detail),
      ),
    ),
  );
}

/**
 * The chart of `card` drawn in `width` pixels (a phone's column or a Mac's), its height a step under 480: the plot is
 * drawn as large as it shows, so its ticks and labels stay the UI's text size rather than scaling with the card.
 * @param {Chart} card
 * @param {number} width
 * @returns {SVGElement}
 */
function chartSvg(card, width) {
  const drawn = Math.max(MIN_WIDTH, Math.round(width));
  const height = drawn < 480 ? SMALL_HEIGHT : HEIGHT;
  const drawing = card.chart_type === "pie" ? pie(card, drawn, height) : cartesian(card, drawn, height);
  return svg(
    "svg",
    {
      viewBox: `0 0 ${drawn} ${height}`,
      width: drawn,
      height,
      role: "img",
      "aria-label": t("cards.chartLabel", { title: card.title, type: t(`cards.type.${card.chart_type}`) }),
    },
    drawing,
  );
}

/**
 * A chart card: its title, the axes it names, the plot at the card's width (drawn again when the card is resized, as a
 * window is or a side panel opens), its legend and its data table.
 * The chart follows its plot's size and the page's type size while its owner, the conversation's timeline, holds it, and
 * is let go when the conversation is left: `holding` takes what does it (item 2708). Whether the plot is on the page
 * says nothing of that. A row never opened has its steps drawn off the page until it first opens, and a browser may or
 * may not report that plot's size; a row closed again keeps its plot on the page with no size.
 * @param {Chart} card
 * @param {(columns: string[], rows: (string | number)[][]) => HTMLElement} table
 * @param {Set<() => void>} holding
 * @returns {HTMLElement}
 */
export function cardChart(card, table, holding) {
  const plot = el("div", { class: "chat-chart-plot" });
  let drawn = 0;
  let queued = false;
  let letGo = false;
  const draw = () => {
    if (letGo) {
      return;
    }
    const width = Math.floor(plot.clientWidth || plot.parentElement?.clientWidth || FALLBACK_WIDTH);
    if (width === drawn) {
      return;
    }
    drawn = width;
    plot.replaceChildren(chartSvg(card, width));
  };
  const schedule = () => {
    if (queued) {
      return;
    }
    queued = true;
    requestAnimationFrame(() => {
      queued = false;
      draw();
    });
  };
  /** @type {ResizeObserver | null} */
  let observer = null;
  const release = () => {
    letGo = true;
    observer?.disconnect();
    unfollow();
    holding.delete(release);
  };
  // A plot not on the page yet is drawn when it joins: its size changes then, which the observer sees. Until then a
  // change of type size has nothing to redraw.
  const redraw = () => {
    drawn = 0;
    if (plot.isConnected) {
      schedule();
    }
  };
  if (typeof ResizeObserver === "function") {
    observer = new ResizeObserver(() => {
      if (plot.isConnected) {
        schedule();
      }
    });
    observer.observe(plot);
  }
  const unfollow = followType(redraw);
  holding.add(release);
  schedule();
  const axes = [card.x_label, card.y_label, card.unit].filter((text) => text !== null).join(" · ");
  return el(
    "section",
    { class: "chat-card chat-chart" },
    el("h3", null, card.title, " ", experimentalBadge()),
    axes === "" ? null : el("p", { class: "chat-chart-axes" }, axes),
    plot,
    legend(card),
    el(
      "details",
      null,
      el("summary", null, t("cards.chartData")),
      table(
        [card.x_label ?? "X", ...card.series.map((series) => series.name)],
        card.x.map((value, index) => [value, ...card.series.map((series) => series.values[index])]),
      ),
    ),
  );
}
