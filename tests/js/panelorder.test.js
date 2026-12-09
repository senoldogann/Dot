// The order of the side panel's sections and which show (panelorder.js, item 2173): a viewer's choice read against the
// sections the page has now, moved and toggled. Pure, so it runs under Node.

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  arrangeSections,
  defaultChoices,
  dropBefore,
  parseChoices,
  withLeftOut,
  withMoved,
  withShown,
} from "../../src/dotagent/server/static/js/panelorder.js";

const DEFAULTS = [
  { id: "outcome", shownAtFirst: true },
  { id: "recap", shownAtFirst: true },
  { id: "lineage", shownAtFirst: true },
  { id: "macScreen", shownAtFirst: false },
];

const ids = (choices) => choices.map((choice) => choice.id);

test("a viewer who chose nothing sees the page's order, each section as the page shows it at first", () => {
  assert.deepEqual(arrangeSections(DEFAULTS, null), defaultChoices(DEFAULTS));
  assert.deepEqual(defaultChoices(DEFAULTS).at(-1), { id: "macScreen", shown: false });
});

test("a kept choice is read back; what is not a list of { id, shown } is no choice", () => {
  assert.deepEqual(parseChoices('[{"id":"recap","shown":false}]'), [{ id: "recap", shown: false }]);
  assert.equal(parseChoices(null), null);
  assert.equal(parseChoices("not json"), null);
  assert.equal(parseChoices('{"id":"recap"}'), null);
  assert.equal(parseChoices('[{"id":"recap","shown":"no"}]'), null);
});

test("the viewer's order holds; a section the page gained comes in after the one before it; one it lost goes", () => {
  const saved = [
    { id: "lineage", shown: true },
    { id: "gone", shown: true },
    { id: "outcome", shown: false },
  ];
  const arranged = arrangeSections(DEFAULTS, saved);
  // recap comes after outcome, macScreen after lineage: each after the section before it on the page's list.
  assert.deepEqual(ids(arranged), ["lineage", "macScreen", "outcome", "recap"]);
  assert.deepEqual(arranged[2], { id: "outcome", shown: false });
  assert.deepEqual(arranged[3], { id: "recap", shown: true });
  // A section new at the head of the page's list comes first.
  assert.deepEqual(ids(arrangeSections(DEFAULTS, [{ id: "recap", shown: true }])), ["outcome", "recap", "lineage", "macScreen"]);
});

test("a section is shown or hidden alone, and moved before another or to the end", () => {
  const choices = defaultChoices(DEFAULTS);
  assert.deepEqual(withShown(choices, "recap", false)[1], { id: "recap", shown: false });
  assert.deepEqual(withShown(choices, "recap", false)[0], choices[0]);
  assert.deepEqual(ids(withMoved(choices, "lineage", "outcome")), ["lineage", "outcome", "recap", "macScreen"]);
  assert.deepEqual(ids(withMoved(choices, "outcome", null)), ["recap", "lineage", "macScreen", "outcome"]);
  assert.deepEqual(ids(withMoved(choices, "outcome", "lineage")), ["recap", "outcome", "lineage", "macScreen"]);
  assert.equal(withMoved(choices, "recap", "recap"), choices);
});

test("a dragged section lands before the first other section whose middle is below its own", () => {
  const others = [
    { id: "a", middle: 50 },
    { id: "b", middle: 150 },
  ];
  assert.equal(dropBefore(others, 10), "a");
  assert.equal(dropBefore(others, 100), "b");
  assert.equal(dropBefore(others, 400), null);
});

test("a section the panel left out keeps its place and its choice as the others are moved, hidden or reset", () => {
  const all = withShown(defaultChoices(DEFAULTS), "lineage", false);
  const shown = all.filter((choice) => choice.id !== "lineage");
  const moved = withMoved(shown, "outcome", null);
  assert.deepEqual(withLeftOut(moved, all), [
    { id: "recap", shown: true },
    { id: "macScreen", shown: false },
    { id: "lineage", shown: false },
    { id: "outcome", shown: true },
  ]);
  assert.deepEqual(withLeftOut(withShown(shown, "recap", false), all), [
    { id: "outcome", shown: true },
    { id: "recap", shown: false },
    { id: "lineage", shown: false },
    { id: "macScreen", shown: false },
  ]);
  assert.deepEqual(withLeftOut(defaultChoices(DEFAULTS.filter((s) => s.id !== "lineage")), all), all, "a reset keeps it");
  assert.deepEqual(withLeftOut(all, all), all);
});
