"""The pages that runs showed (``show_page``), served at ``/pages/<id>`` for the frames of the UI to show, or full size.

The daemon serves a page as the run wrote it, after a bootstrap of its own, and the guard sandboxes it
(``PAGE_HEADERS``): its origin is opaque, so its scripts reach nothing of Dot's. The bootstrap gives the page the CSS
variables of :data:`THEME_VARIABLES`, and speaks five messages of the MCP Apps protocol (JSON-RPC 2.0 over
``postMessage``) with the frame it is in:

- ``ui/notifications/host-context-changed`` from the frame: the conversation's theme, ``{"theme": "light" | "dark",
  "displayMode": "inline" | "fullscreen", "styles": {"variables": {name: value}}}``. The frame puts the same object in
  the address it loads, after ``#dot-theme=``, so that the page is drawn in that theme from the first; the bootstrap
  takes it out of the address again.
- ``ui/notifications/size-changed`` to the frame: ``{"height": pixels}``, every time the page's height changes.
- ``ui/open-link`` to the frame: ``{"url": address}``, for a link to another page that the user clicked; the frame
  opens it in the user's browser. A page opened full size follows its links itself.
- ``ui/notifications/zoom`` to the frame: ``{"phase": "start" | "move" | "end" | "step", "ratio": number, "x": pixels,
  "y": pixels}``, only while the frame says the page is full screen (``displayMode`` of the host context, item 1056):
  a pinch of two fingers (its ratio to where it started) or the trackpad's (a step), about a point of the frame, which
  the viewer zooms by, as a page in a frame cannot be zoomed on a phone.
- ``ui/message`` to the frame: ``{"role": "user", "content": [{"type": "text", "text": words}]}``, for a choice the
  page offers that the user tapped (item 658): an element with ``data-answer`` sends its words, and the page's own
  scripts may send the same after a click. The frame writes the words into the message box, for the user to send.
"""

import re
from html import escape

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from dotagent.agent.pages import LAYOUT_VARIABLES, PAGES_PREFIX, THEME_VARIABLES
from dotagent.server.context import ServerContext
from dotagent.store.models import ShownPage

# What the page is drawn with before its own styles: Dot's colours, type, spacing and corners for light and dark, on
# the background of the conversation, inside the frame's border (item 2672). The page sits in the conversation, so no
# scrollbar of its own shows, and its headings, tables, code and boxes are the chat's. Its pictures and drawings shrink
# with the column; code wider than the column scrolls in its own box, never the page sideways. A table is a block of
# its own for the same reason: a table's min-content width can pass the column, and then the table scrolls, not the
# page.
_RULES: str = """
*,*::before,*::after{box-sizing:border-box}
html{background:var(--background);color:var(--foreground);font-family:var(--font-sans);font-size:var(--text-md);
line-height:var(--leading-md);-webkit-text-size-adjust:100%;scrollbar-width:none}
html::-webkit-scrollbar{display:none}
body{margin:0;padding:var(--space-4);font-weight:var(--weight-text);-webkit-font-smoothing:antialiased;text-wrap:pretty;
overflow-wrap:break-word}
h1,h2,h3,h4{margin:0 0 var(--space-2);font-weight:var(--weight-title);letter-spacing:var(--tracking-title);
text-wrap:balance}
h1{font-size:var(--text-2xl);line-height:var(--leading-2xl)}
h2{font-size:var(--text-xl);line-height:var(--leading-xl)}
h3{font-size:var(--text-lg);line-height:var(--leading-lg)}
h4{font-size:var(--text-md);line-height:var(--leading-md)}
p,ul,ol,dl,blockquote,figure,pre,table{margin:0 0 var(--space-3)}
p:last-child,ul:last-child,ol:last-child,dl:last-child,blockquote:last-child,figure:last-child,pre:last-child,
table:last-child{margin-block-end:0}
small{font-size:var(--text-xs);line-height:var(--leading-xs)}
strong,b{font-weight:var(--weight-label)}
a{color:var(--accent);text-decoration:underline;text-underline-offset:2px}
code,kbd,samp{font-family:var(--font-mono);font-size:var(--text-sm)}
pre{overflow-x:auto;overflow-wrap:normal;padding:var(--space-3);border-radius:var(--radius-sm);background:var(--muted);
font-size:var(--text-sm);line-height:var(--leading-sm)}
pre code{font-size:inherit}
figure{margin:0 0 var(--space-3)}
figcaption{margin-top:var(--space-1);color:var(--muted-foreground);font-size:var(--text-xs);line-height:var(--leading-xs)}
img,svg,video,canvas{max-width:100%;height:auto}
table{display:block;max-width:100%;overflow-x:auto;width:100%;border-collapse:collapse;font-size:var(--text-sm);
line-height:var(--leading-sm);font-variant-numeric:tabular-nums}
caption{caption-side:top;padding:0 0 var(--space-2);color:var(--muted-foreground);font-size:var(--text-xs);
text-align:start}
th,td{padding:var(--space-2) var(--space-3);border-bottom:1px solid var(--border);text-align:start;vertical-align:top;
overflow-wrap:break-word}
th{color:var(--muted-foreground);font-size:var(--text-xs);line-height:var(--leading-xs);font-weight:var(--weight-label)}
tbody tr:last-child td{border-bottom:0}
hr{border:0;border-top:1px solid var(--border);margin:var(--space-4) 0}
blockquote{margin:0 0 var(--space-3);padding-left:var(--space-3);border-left:3px solid var(--border);
color:var(--muted-foreground)}
ul,ol{padding-left:var(--space-5)}
li+li{margin-top:var(--space-1)}
dt{font-weight:var(--weight-label)}
dd{margin:0 0 var(--space-2)}
input,button,select,textarea{font:inherit}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
::selection{background:var(--accent);color:var(--accent-foreground)}
.card{background:var(--card);border:1px solid var(--border);border-radius:var(--radius-section);
padding:var(--space-4)}
"""
# A plan or a ranked list (item 2458, the owner's reference of 2026-12-02): the line that matters in a blue callout,
# and numbered steps on a thin line, each a bold title over a short detail with its links.
_PLAN_RULES: str = """
.callout{margin:var(--space-4) 0;padding:var(--space-3) var(--space-4);border-left:3px solid var(--chart-1);
border-radius:var(--radius);background:color-mix(in srgb,var(--chart-1) 10%,transparent)}
.callout>strong:first-child{display:block;margin-bottom:var(--space-half)}
ol.steps{list-style:none;counter-reset:step;margin:var(--space-4) 0;padding:0}
ol.steps>li{counter-increment:step;position:relative;padding:0 0 var(--space-4) 40px;color:var(--muted-foreground)}
ol.steps>li::before{content:counter(step);position:absolute;left:0;top:0;width:24px;height:24px;
box-sizing:border-box;border:1px solid var(--border);border-radius:50%;display:grid;place-items:center;
font-size:var(--text-xs);font-weight:var(--weight-label);color:var(--foreground)}
ol.steps>li:not(:last-child)::after{content:"";position:absolute;left:12px;top:30px;bottom:6px;width:1px;
background:var(--border)}
ol.steps>li>strong:first-child{display:block;margin-bottom:var(--space-half);color:var(--foreground);
font-size:var(--text-lg);line-height:var(--leading-lg);font-weight:var(--weight-label)}
:is(.callout,ol.steps) a{color:inherit;text-underline-offset:2px}
@media (max-width:480px){body{padding:var(--space-3)}
h1{font-size:var(--text-xl);line-height:var(--leading-xl)}
th,td{padding:var(--space-2)}}
"""
_VARIABLES: str = "".join(f"{name}:{value};" for name, value in (*THEME_VARIABLES, *LAYOUT_VARIABLES))
_DEFAULT_STYLE: str = f":root{{color-scheme:light dark;{_VARIABLES}}}{_RULES}{_PLAN_RULES}"

# The bootstrap: the theme from the address and from the frame, the page's height, and the links clicked.
_BOOTSTRAP: str = """(() => {
  "use strict";
  const CONTEXT_CHANGED = "ui/notifications/host-context-changed";
  const SIZE_CHANGED = "ui/notifications/size-changed";
  const OPEN_LINK = "ui/open-link";
  const MESSAGE = "ui/message";
  const ZOOM = "ui/notifications/zoom";
  const NAME = /^--[a-z0-9-]+$/;
  // Whether the frame shows the page full screen (the host context's displayMode): there two fingers and the
  // trackpad's pinch zoom the viewer (item 1056), which a frame's page cannot be on a phone.
  let fullscreen = false;
  const theme = document.getElementById("dot-theme");
  const framed = window.parent !== window;

  // The conversation's theme, as the frame sends it: its values take the place of Dot's own.
  function paint(context) {
    fullscreen = context?.displayMode === "fullscreen";
    if (fullscreen && framed) {
      listenForPinch();
    }
    const variables = context?.styles?.variables;
    if (typeof variables !== "object" || variables === null) {
      return;
    }
    let rules = `:root{color-scheme:${context.theme === "dark" ? "dark" : "light"};`;
    for (const [name, value] of Object.entries(variables)) {
      if (NAME.test(name) && typeof value === "string") {
        rules += `${name}:${value.replace(/[;{}<>\\\\]/g, "")};`;
      }
    }
    theme.textContent = `${rules}}`;
  }

  try {
    const given = new URLSearchParams(location.hash.slice(1)).get("dot-theme");
    if (given !== null) {
      paint(JSON.parse(given));
      history.replaceState(history.state, "", location.pathname + location.search);
    }
  } catch {
    // An address whose theme cannot be read leaves the page in Dot's own colours.
  }

  window.addEventListener("message", (event) => {
    const message = event.data;
    if (framed && event.source === window.parent && message?.jsonrpc === "2.0" && message.method === CONTEXT_CHANGED) {
      paint(message.params);
    }
  });

  if (!framed) {
    return;
  }
  // A link to another page that the user clicked opens in their browser rather than in the frame; a link within the
  // page, and a click the page's own scripts took, stay as they are.
  let requests = 0;
  window.addEventListener("click", (event) => {
    if (!event.isTrusted || event.defaultPrevented) {
      return;
    }
    const link = event.composedPath().find((node) => node instanceof Element && node.matches("a[href], area[href]"));
    if (link === undefined) {
      return;
    }
    let url;
    try {
      url = new URL(link.getAttribute("href"), document.baseURI);
    } catch {
      return;
    }
    if (!/^https?:$/.test(url.protocol) || url.href.split("#")[0] === location.href.split("#")[0]) {
      return;
    }
    event.preventDefault();
    requests += 1;
    window.parent.postMessage(
      { jsonrpc: "2.0", id: `dot-link-${requests}`, method: OPEN_LINK, params: { url: url.href } },
      "*",
    );
  });

  // A choice the page offers (item 658): an element with data-answer that the user tapped gives its words to the
  // frame, which writes them into the message box for the user to send.
  window.addEventListener("click", (event) => {
    if (!event.isTrusted || event.defaultPrevented) {
      return;
    }
    const choice = event.composedPath().find((node) => node instanceof Element && node.hasAttribute("data-answer"));
    const text = choice?.getAttribute("data-answer")?.trim() ?? "";
    if (text === "") {
      return;
    }
    event.preventDefault();
    requests += 1;
    window.parent.postMessage(
      {
        jsonrpc: "2.0",
        id: `dot-answer-${requests}`,
        method: MESSAGE,
        params: { role: "user", content: [{ type: "text", text }] },
      },
      "*",
    );
  });

  // Full screen, a pinch of two fingers and the trackpad's (the wheel with Ctrl) are the viewer's to zoom with (item
  // 1056): the frame is told the pinch's ratio and the point between the fingers, in the frame's own coordinates.
  function zoom(phase, ratio, x, y) {
    window.parent.postMessage({ jsonrpc: "2.0", method: ZOOM, params: { phase, ratio, x, y } }, "*");
  }
  let pinch = null;
  function apart(touches) {
    const [a, b] = touches;
    return {
      distance: Math.max(1, Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY)),
      x: (a.clientX + b.clientX) / 2,
      y: (a.clientY + b.clientY) / 2,
    };
  }
  // Listened for only once the page is full screen: a listener that may stop a scroll makes the browser wait for it at
  // every scroll, which a page in the conversation is spared.
  let listening = false;
  function listenForPinch() {
    if (listening) {
      return;
    }
    listening = true;
    window.addEventListener(
      "touchstart",
      (event) => {
        if (fullscreen && event.touches.length === 2) {
          pinch = apart(event.touches);
          zoom("start", 1, pinch.x, pinch.y);
        }
      },
      { passive: true },
    );
    window.addEventListener(
      "touchmove",
      (event) => {
        if (pinch !== null && event.touches.length === 2) {
          event.preventDefault();
          const now = apart(event.touches);
          zoom("move", now.distance / pinch.distance, pinch.x, pinch.y);
        }
      },
      { passive: false },
    );
    window.addEventListener("touchend", (event) => {
      if (pinch !== null && event.touches.length < 2) {
        pinch = null;
        zoom("end", 1, 0, 0);
      }
    });
    window.addEventListener(
      "wheel",
      (event) => {
        if (fullscreen && event.ctrlKey) {
          event.preventDefault();
          zoom("step", Math.exp(-event.deltaY / 200), event.clientX, event.clientY);
        }
      },
      { passive: false },
    );
  }

  // The page's height: what overflows the frame, or, when the page is shorter than the frame, the page itself.
  let reported = 0;
  function report() {
    const root = document.documentElement;
    const height = Math.ceil(
      root.scrollHeight > root.clientHeight ? root.scrollHeight : root.getBoundingClientRect().height,
    );
    if (height !== reported) {
      reported = height;
      window.parent.postMessage({ jsonrpc: "2.0", method: SIZE_CHANGED, params: { height } }, "*");
    }
  }
  const observer = new ResizeObserver(report);
  observer.observe(document.documentElement);
  document.addEventListener("DOMContentLoaded", () => {
    if (document.body !== null) {
      observer.observe(document.body);
    }
    report();
  });
  window.addEventListener("load", report);
})();
"""
_HEAD: str = (
    '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
    f'<style>{_DEFAULT_STYLE}</style><style id="dot-theme"></style><script>{_BOOTSTRAP}</script>'
)
_TITLE: re.Pattern[str] = re.compile(r"<title[\s>]", re.IGNORECASE)


def framed_page(title: str, html: str) -> str:
    """The document served for a page: the bootstrap, the page's title unless it has one, then the page as the run
    wrote it. The HTML parser takes a doctype, ``<html>`` or ``<head>`` of the page that comes after the bootstrap as
    it takes any one repeated: it drops the doctype and the ``<head>`` tag, gives ``<html>``'s attributes to the root,
    and reads on."""
    named: str = "" if _TITLE.search(html) else f"<title>{escape(title)}</title>"
    return f"{_HEAD}{named}{html}"


def pages_router(ctx: ServerContext) -> APIRouter:
    router: APIRouter = APIRouter()

    @router.get(f"{PAGES_PREFIX}{{page_id}}", response_class=HTMLResponse)
    async def page(page_id: str) -> HTMLResponse:
        """A page a run showed, to whoever names its id; the guard sandboxes it. 404 for an id that names none."""
        shown: ShownPage = await ctx.runtime.store.get_shown_page(page_id)
        return HTMLResponse(framed_page(shown.title, shown.html))

    return router
