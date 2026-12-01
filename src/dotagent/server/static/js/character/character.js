// A character on the page: bloub's engine drawn into an SVG built with DOM calls and driven by the page's ticker.
// `mountCharacter(parent, options)` appends the SVG and returns a handle whose setters change the state (the
// animation), the rest expression, the shape and the colour, point the gaze, freeze and resume the motion, and
// remove it. A character that is not moving (`moving: false`, `freeze()`, or `prefers-reduced-motion`) shows one
// still frame of its state at the date where the state reads best, and never joins the loop. The SVG carries
// `data-animation`, `data-shape`, `data-expression`, `data-colour` and `data-still`. `tight: true` crops the viewBox
// to the body (no room for the rings), for a face drawn small.
import { svg } from "../dom.js";
import { CharacterEngine, SHAPE_MORPH } from "./engine.js";
import { DEFAULT_EXPRESSION, EXPRESSION_BY_ID } from "./expressions.js";
import { HALF_VIEWBOX, RADIUS } from "./repere.js";
import { COLOUR_BY_ID, DEFAULT_COLOUR, DEFAULT_SHAPE, SHAPE_BY_ID } from "./skins.js";
import { POSES, STATE_BY_ID } from "./states.js";
import { ticker } from "./ticker.js";

const REDUCED = window.matchMedia("(prefers-reduced-motion: reduce)");
let nextId = 0;

function known(map, id, what) {
  const found = map.get(id);
  if (!found) throw new RangeError(`unknown character ${what}: ${id}`);
  return found;
}

// Keeps a group's children in step with a list: one child per item, keyed by `keyOf(item, index)`, made on first
// sight, updated every frame, removed when its item is gone. Two items with one key would share a child, the last
// drawn over the first while another child kept its old picture (item 112), so a repeated key is an error.
function sync(group, items, keyOf, make, update) {
  const existing = new Map();
  for (const child of group.children) existing.set(child.dataset.key, child);
  const seen = new Set();
  for (const [index, item] of items.entries()) {
    const key = keyOf(item, index);
    if (seen.has(key)) throw new Error(`two items of one character drawing share the key ${key}`);
    seen.add(key);
    let node = existing.get(key);
    if (!node) {
      node = make(item);
      node.dataset.key = key;
      group.append(node);
    }
    update(node, item);
  }
  for (const [key, node] of existing) if (!seen.has(key)) node.remove();
}

// An attribute is written only when its value changed: a face that moves writes every part of its drawing each frame,
// and about two in three of those values are the frame before's (a ring's opacity, a dot's radius). The browser lays
// out and styles again for every write, the same value or not.
function put(node, name, value) {
  const text = String(value);
  if (node.getAttribute(name) !== text) node.setAttribute(name, text);
}

function setAttributes(node, attributes) {
  for (const [name, value] of Object.entries(attributes)) put(node, name, value);
}

// Every moving face is drawn at 30 frames a second rather than at the screen's rate (a 120 Hz screen's 120): its motion
// reads the same, and each frame styles and lays out the page again. The 20 px face of a run at work was half the
// page's work while the run waited, until faces that small moved at 30; the home's large face, drawn at 60, kept the
// main thread busy 10 to 13 % of the time while the page sat still (item 2321). The 4 ms spare lets a 60 Hz screen
// draw every second frame rather than every third when frames come a little early.
const FACE_FRAME = 1 / 30 - 0.004;

// A dot is a disc, except when the state gives it a shape (the teardrop of the leaning "!"): that path is in ball
// radii about the origin, so it is placed with translate, rotate and scale. A particle's depth fades it into the
// ground.
function dotNode(dot) {
  return svg(dot.d ? "path" : "circle", null);
}

function paintDot(node, dot) {
  const opacity = dot.opacity * (dot.depth === undefined ? 1 : dot.depth);
  if (dot.d) setAttributes(node, { d: dot.d, transform: `translate(${dot.x} ${dot.y}) rotate(${dot.rot ?? 0}) scale(${RADIUS})`, opacity });
  else setAttributes(node, { cx: dot.x, cy: dot.y, r: dot.r, opacity });
}

function arcPath() {
  return svg("path", null);
}

function gradientNode(uid, arc) {
  return svg(
    "linearGradient",
    { id: `${uid}-${arc.id}`, gradientUnits: "userSpaceOnUse" },
    ...arc.grad.stops.map((_, i) => svg("stop", { offset: i / (arc.grad.stops.length - 1) })),
  );
}

export function mountCharacter(parent, options) {
  const uid = `character-${nextId++}`;
  const size = options.size ?? 96;
  const vb = options.tight ? RADIUS * 1.2 : HALF_VIEWBOX;
  const box = { x: -vb, y: -vb, width: vb * 2, height: vb * 2 };

  const maskBody = svg("path", { fill: "#fff" });
  const maskEyes = svg("g", { fill: "#000" });
  const notch = svg("circle", { fill: "#000", r: 0 });
  const mask = svg("mask", { id: `${uid}-mask`, maskUnits: "userSpaceOnUse", ...box }, maskBody, maskEyes, notch);
  const gradients = svg("g", null);
  const defs = svg("defs", null, mask, gradients);
  // The back half of the orbits is drawn before the body, so the body hides it.
  const back = svg("g", { class: "character-arcs", fill: "none", "stroke-linecap": "round" });
  const dotsBehind = svg("g", { class: "character-dots" });
  // The eyes are holes in the body; an opaque ground in the body's exact shape sits under it so what is drawn
  // behind (the rings' back half, the particles) does not show through them.
  const paper = svg("path", { class: "character-paper" });
  const ink = svg("rect", { class: "character-ink", ...box });
  const body = svg("g", null, paper, svg("g", { mask: `url(#${uid}-mask)` }, ink));
  const dotsFront = svg("g", { class: "character-dots" });
  const notif = svg("circle", { class: "character-notif", r: 0 });
  const front = svg("g", { class: "character-arcs", fill: "none", "stroke-linecap": "round" });
  const element = svg(
    "svg",
    {
      class: "character",
      viewBox: `${-vb} ${-vb} ${vb * 2} ${vb * 2}`,
      width: size,
      height: size,
      role: options.label ? "img" : null,
      "aria-label": options.label || null,
      "aria-hidden": options.label ? null : "true",
    },
    defs,
    back,
    dotsBehind,
    body,
    dotsFront,
    notif,
    front,
  );

  let shape = known(SHAPE_BY_ID, options.shape ?? DEFAULT_SHAPE, "shape");
  let expression = known(EXPRESSION_BY_ID, options.expression ?? DEFAULT_EXPRESSION, "expression");
  let state = options.state ?? "idle";
  known(STATE_BY_ID, state, "state");
  const engine = new CharacterEngine(RADIUS, state, shape.radii, expression);
  // Each character keeps its own clock, started at a different second so two faces do not blink as one.
  let clock = options.phase ?? Math.random() * 7;
  let wanted = options.moving ?? true;
  // Whether the face moves (its clock runs from the ticker while it is in sight), and whether the ticker draws it now.
  let subscribed = false;
  let ticking = false;
  // The time since the last drawing.
  let owed = 0;
  // A moving face out of sight (scrolled away, in a page not shown, under `display: none`) is not drawn, nor its clock
  // run, until it is back (item 2321): nobody sees it, and each frame would still style and lay out the page. The page
  // away (another window in front, the tab hidden) stops the whole ticker (ticker.js). Made when the face first moves:
  // a still face in a row needs none. In sight until the observer first says otherwise.
  let inSight = true;
  let sight = null;
  function follow() {
    const drawing = subscribed && inSight;
    if (drawing && !ticking) ticker.add(tick);
    else if (!drawing && ticking) ticker.remove(tick);
    ticking = drawing;
  }
  function watchSight() {
    sight ??= new IntersectionObserver((entries) => {
      inSight = entries[entries.length - 1].isIntersecting;
      follow();
    });
    sight.observe(element);
  }

  const paintArcs = (group, arcs, side) =>
    sync(group, arcs, (arc) => arc.id, arcPath, (node, arc) =>
      setAttributes(node, { d: arc[side], stroke: `url(#${uid}-${arc.id})`, "stroke-width": arc.width, opacity: arc.opacity }),
    );

  function render(frame) {
    put(maskBody, "d", frame.bodyPath);
    put(paper, "d", frame.bodyPath);
    put(body, "opacity", frame.bodyAlpha);
    sync(maskEyes, frame.eyes, (_, i) => String(i), () => svg("path", null), (node, eye) =>
      setAttributes(node, { d: eye.d, transform: eye.matrix, opacity: eye.alpha }),
    );
    setAttributes(notch, frame.notch ? { cx: frame.notch.x, cy: frame.notch.y, r: frame.notch.r } : { r: 0 });
    setAttributes(notif, frame.notif ? { cx: frame.notif.x, cy: frame.notif.y, r: frame.notif.r } : { r: 0 });
    sync(gradients, frame.arcs, (arc) => arc.id, (arc) => gradientNode(uid, arc), (node, arc) => {
      setAttributes(node, { x1: arc.grad.x1, y1: arc.grad.y1, x2: arc.grad.x2, y2: arc.grad.y2 });
      for (const [i, stop] of [...node.children].entries()) put(stop, "stop-color", arc.grad.stops[i]);
    });
    paintArcs(back, frame.arcs, "back");
    paintArcs(front, frame.arcs, "front");
    const dots = frame.dots.map((dot, i) => ({ ...dot, key: `${i}:${dot.d ? "p" : "c"}` }));
    sync(frame.dotsBehind ? dotsBehind : dotsFront, dots, (dot) => dot.key, dotNode, paintDot);
    sync(frame.dotsBehind ? dotsFront : dotsBehind, [], () => "", dotNode, paintDot);
  }

  // When a shape or an expression is set: the live clock while moving, so the change is a morph; a time already
  // past while still (item 107), since the still frame is sampled at the pose's own time, before any morph begun at
  // the clock, and would keep the old look.
  function morphAt() {
    return subscribed ? clock : -SHAPE_MORPH;
  }

  // The frame at `clock`, or the state's best-read frame when still.
  function still() {
    engine.reset(state, 0);
    render(engine.sample(POSES[state] ?? 1));
  }

  function tick(dt) {
    clock += dt;
    owed += dt;
    if (owed < FACE_FRAME) return;
    owed = 0;
    render(engine.sample(clock));
  }

  function moving() {
    return wanted && !REDUCED.matches;
  }

  function apply() {
    const now = moving();
    element.dataset.still = now ? "false" : "true";
    if (now && !subscribed) {
      subscribed = true;
      follow();
      watchSight();
      render(engine.sample(clock));
    } else if (!now && subscribed) {
      subscribed = false;
      follow();
      sight?.disconnect();
      sight = null;
      inSight = true;
      still();
    } else if (!now) {
      still();
    }
  }

  // The media query is watched only while the character wants to move: a still face in a row has no need of it.
  const onReduced = () => apply();
  let watching = false;
  function watch() {
    if (wanted && !watching) REDUCED.addEventListener("change", onReduced);
    if (!wanted && watching) REDUCED.removeEventListener("change", onReduced);
    watching = wanted;
  }

  element.dataset.animation = state;
  element.dataset.shape = shape.id;
  element.dataset.expression = expression.id;
  element.dataset.colour = known(COLOUR_BY_ID, options.colour ?? DEFAULT_COLOUR, "colour").id;
  parent.append(element);
  watch();
  apply();

  return {
    element,
    get state() {
      return state;
    },
    setState(id) {
      known(STATE_BY_ID, id, "state");
      if (id === state) return;
      state = id;
      element.dataset.animation = id;
      if (subscribed) engine.setState(id, clock);
      else still();
    },
    setExpression(id) {
      expression = known(EXPRESSION_BY_ID, id, "expression");
      element.dataset.expression = id;
      engine.setExpression(expression, morphAt());
      if (!subscribed) still();
    },
    setShape(id) {
      shape = known(SHAPE_BY_ID, id, "shape");
      element.dataset.shape = id;
      engine.setShape(shape.radii, morphAt());
      if (!subscribed) still();
    },
    setColour(id) {
      element.dataset.colour = known(COLOUR_BY_ID, id, "colour").id;
    },
    // `look` is {yaw, pitch, mix, spin, wander} in the engine's terms, or null for the state's own gaze.
    setLook(look) {
      engine.setLook(look, clock);
    },
    freeze() {
      wanted = false;
      watch();
      apply();
    },
    resume() {
      wanted = true;
      watch();
      apply();
    },
    destroy() {
      wanted = false;
      watch();
      subscribed = false;
      follow();
      sight?.disconnect();
      element.remove();
    },
  };
}
