// What a chart card of a chat holds on the page while it stands (item 2672's type follow, chatcardchart.js) and lets go
// of when its owner, the chat's timeline, goes (item 2708, #1862). A helper row's steps join the page the first time the
// row opens, so a chart of a row never opened is drawn in a detached plot: it has no size to change, and nothing but
// its owner can tell it the page left. The page is a small stand-in here, as in the tests of the other modules that
// need one; what is measured is what the chart keeps hold of.

import assert from "node:assert/strict";
import test from "node:test";

class Node_ {
  constructor() {
    this.parentNode = null;
    this.children = [];
  }
  append(...nodes) {
    for (const node of nodes) {
      node.parentNode?.children.splice(node.parentNode.children.indexOf(node), 1);
      node.parentNode = this;
      this.children.push(node);
    }
  }
  replaceChildren(...nodes) {
    for (const child of this.children) {
      child.parentNode = null;
    }
    this.children = [];
    this.append(...nodes);
  }
  remove() {
    this.parentNode?.children.splice(this.parentNode.children.indexOf(this), 1);
    this.parentNode = null;
  }
  get parentElement() {
    return this.parentNode;
  }
  get isConnected() {
    let node = this;
    while (node.parentNode !== null) {
      node = node.parentNode;
    }
    return node === page;
  }
  get clientWidth() {
    return this.isConnected ? 400 : 0;
  }
}
class Element_ extends Node_ {
  constructor(tag) {
    super();
    this.tag = tag;
    this.attributes = {};
    this.dataset = {};
    this.style = {};
  }
  setAttribute(name, value) {
    this.attributes[name] = value;
  }
  addEventListener() {}
}
class Text_ extends Node_ {}
const page = new Element_("html");
const body = new Element_("body");
page.append(body);

// Every observer the code made, with the callback it was given.
const observers = [];
globalThis.ResizeObserver = class {
  constructor(callback) {
    this.callback = callback;
    this.targets = [];
    this.live = true;
    observers.push(this);
  }
  observe(target) {
    this.targets.push(target);
  }
  disconnect() {
    this.live = false;
  }
};
const frames = [];
globalThis.requestAnimationFrame = (run) => frames.push(run);
globalThis.Node = Node_;
globalThis.getComputedStyle = () => ({ getPropertyValue: () => "" });
globalThis.document = {
  body,
  documentElement: page,
  createElement: (tag) => (tag === "canvas" ? { getContext: () => null } : new Element_(tag)),
  createElementNS: (_space, tag) => new Element_(tag),
  createTextNode: (text) => Object.assign(new Text_(), { text }),
};

const { cardChart, typeFollowers } = await import("../../src/dotagent/server/static/js/chatcardchart.js");

const CARD = {
  kind: "chart",
  title: "Visits",
  chart_type: "line",
  x: ["Mon", "Tue", "Wed"],
  series: [{ name: "Web", values: [3, 5, 4] }],
  x_label: null,
  y_label: null,
  unit: null,
};
const table = () => new Element_("table");

/** The chart's plot, the element its size and its place on the page are watched on. */
function plotOf(section) {
  return section.children.find((child) => child.attributes.class === "chat-chart-plot");
}

function flush() {
  while (frames.length > 0) {
    frames.shift()();
  }
}

// The first chart makes the page's one probe of the type size, so the later ones follow a probe already standing.
const first = cardChart(CARD, table, new Set());
body.append(first);
flush();

test("the charts of rows never opened follow the type size until their owner lets them go", () => {
  const holding = new Set();
  const before = typeFollowers();
  // A helper row's steps are drawn into a body that is not on the page yet (timeline.js `inner`).
  const detached = new Element_("div");
  for (let at = 0; at < 3; at += 1) {
    detached.append(cardChart(CARD, table, holding));
  }
  flush();
  assert.equal(typeFollowers(), before + 3);
  assert.equal(holding.size, 3);
  // The owner is gone: the chat was left with the rows still closed. No size change ever came to say so.
  for (const letGo of holding) {
    letGo();
  }
  assert.equal(typeFollowers(), before);
  assert.equal(observers.filter((observer) => observer.targets.length > 0 && !observer.live).length >= 3, true);
});

test("a repeated visit to chats with such charts leaves nothing following", () => {
  const before = typeFollowers();
  for (let visit = 0; visit < 5; visit += 1) {
    const holding = new Set();
    const rows = new Element_("div");
    rows.append(cardChart(CARD, table, holding), cardChart(CARD, table, holding));
    flush();
    for (const letGo of holding) {
      letGo();
    }
  }
  assert.equal(typeFollowers(), before);
});

test("a chart of a row that is only collapsed is still the page's: its own size does not let it go", () => {
  const holding = new Set();
  const before = typeFollowers();
  const section = cardChart(CARD, table, holding);
  body.append(section);
  flush();
  const observer = observers.at(-1);
  assert.equal(observer.targets[0], plotOf(section));
  // The row folded away: the plot is still in the page, only with no size.
  observer.callback([]);
  assert.equal(observer.live, true);
  assert.equal(typeFollowers(), before + 1);
  // The page was left with the chart in it: only its owner knows, and it lets it go; the plot is not drawn again.
  section.remove();
  for (const letGo of holding) {
    letGo();
  }
  assert.equal(typeFollowers(), before);
  assert.equal(observer.live, false);
  plotOf(section).replaceChildren();
  frames.push(() => undefined);
  flush();
  assert.equal(plotOf(section).children.length, 0, "a chart let go draws nothing more");
});

test("a plot the browser reports while it is off the page (Chromium does once) does not make its chart let go", () => {
  const holding = new Set();
  const before = typeFollowers();
  const row = new Element_("div");
  const section = cardChart(CARD, table, holding);
  row.append(section);
  flush();
  const observer = observers.find((one) => one.targets[0] === plotOf(section));
  observer.callback([]);
  assert.equal(observer.live, true);
  assert.equal(typeFollowers(), before + 1);
  // The row opens: the same observer sees the plot's size and draws it at that width.
  body.append(row);
  observer.callback([]);
  flush();
  assert.equal(plotOf(section).children.length, 1);
  for (const letGo of holding) {
    letGo();
  }
  assert.equal(typeFollowers(), before);
});

test("a type size that changes while a row stays closed does not make its chart let go of the page", () => {
  const holding = new Set();
  const section = cardChart(CARD, table, holding);
  const row = new Element_("div");
  row.append(section);
  flush();
  const before = typeFollowers();
  const probe = observers.find((observer) => observer.targets[0]?.tag === "span");
  probe.callback([]);
  flush();
  assert.equal(typeFollowers(), before, "still a follower");
  assert.equal(plotOf(section).children.length, 1, "drawn once, at the fallback width, not again while off the page");
  // The row opens: the plot joins the page and its size changes, which the observer sees.
  body.append(row);
  const observer = observers.find((one) => one.targets[0] === plotOf(section));
  observer.callback([]);
  flush();
  assert.equal(plotOf(section).children.length, 1);
  for (const letGo of holding) {
    letGo();
  }
  assert.equal(typeFollowers(), before - 1);
});
