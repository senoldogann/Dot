"""The owner's words in a call read in their message as they are heard (item 2887): the bubble of a spoken message takes
the line so far, whole each time, and its Quote gives the words it has when it is pressed (Copy takes them the same
way). The page's own modules in Chrome, served from the static folder alone: no daemon, nothing outside this Mac."""

import functools
import http.server
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.async_api import async_playwright
from tests.smoke.bundled_chromium import bundled_chromium_program

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

STATIC: Path = Path(__file__).resolve().parents[2] / "src" / "dotagent" / "server" / "static"

# A message as the run's page draws it, then the lines of a call as they are heard, and what its bubble, its Copy and
# its Quote hold after each.
SCRIPT: str = """async () => {
  const messages = await import("/js/messages.js");
  const message = messages.userMessage({ text: "", sentAt: 0, files: [], editFromHere: null, id: "u:run" });
  document.body.append(message);
  const bubble = () => message.querySelector(".bubble.user").textContent.trim();
  const seen = [bubble()];
  messages.showHeardWords(message, "what is");
  seen.push(bubble());
  messages.showHeardWords(message, "what is on my calendar");
  seen.push(bubble());
  // A line with nothing in it leaves the words as they are.
  messages.showHeardWords(message, "  ");
  seen.push(bubble());
  let quoted = null;
  document.addEventListener("dot-quote", (event) => { quoted = event.detail; });
  message.querySelector(".message-foot button").click();
  return { seen, quoted, prose: message.querySelectorAll(".bubble.user .prose").length };
}"""


@pytest.fixture(scope="module")
def static_server() -> Iterator[str]:
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(STATIC))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    thread.join()


async def test_a_spoken_message_reads_the_line_so_far(static_server: str) -> None:
    program: Path = await bundled_chromium_program()
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=program, args=["--no-sandbox"])
        try:
            page = await browser.new_page()
            await page.goto(f"{static_server}/js/dom.js")
            seen = await page.evaluate(SCRIPT)
        finally:
            await browser.close()
    assert seen["seen"] == ["", "what is", "what is on my calendar", "what is on my calendar"]
    assert seen["prose"] == 1
    assert seen["quoted"] == "what is on my calendar"
