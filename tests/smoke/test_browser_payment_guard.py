"""The guard that keeps a page script from pressing a control that pays (item 2976), in a real headless Chromium:
the page's copy of the payment words says yes wherever the policy's does, a script's press on a paying control is
stopped however it is made, and a trusted press (browser_act's, the owner's) passes, with the presses and the submit
the page makes of its own right after it."""

import json
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from playwright.async_api import Browser, BrowserContext, Page, Route, async_playwright

from dotagent.browser.payment_guard import PAYMENT_GUARD_BINDING, PAYMENT_GUARD_SCRIPT
from dotagent.policy.elements import label_asks_to_pay

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

# Labels the policy reads as a call to pay, in each shape its patterns know.
_PAYING: tuple[str, ...] = (
    "Pay now",
    "Place order",
    "Place your order",
    "Buy now",
    "Buy",
    "Complete purchase",
    "Confirm and pay",
    "Agree & pay",
    "Pay $19.90",
    "Pay €19,90",
    "Donate",
    "Order now",
    "Lamp · Buy",
    "Total 9 €. Pay",
    "Rent HD $3.99",
    "Subscribe for €4.99/month",
    "Upgrade · 99 TL",
    "Book 2 tickets · $40",
    "Reserve for 2 guests — €50",
    "Book 1500 TL",
    "Şimdi öde",
    "Satın al",
    "Siparişi onayla",
    "Ödemeyi tamamla",
    "SİPARİŞİ ONAYLA",
    "ŞİMDİ ÖDE",
    "ÖDEMEYİ TAMAMLA",
    "SATIN AL",
    "Onayla ve öde",
    "Öde",
    "Vahvista tilaus",
    "Tilaa ja maksa",
    "Maksa",
    "Osta",
    "Top up",
    "Add funds",
)
# Labels the policy reads as plain clicks.
_PLAIN: tuple[str, ...] = (
    "Proceed to checkout",
    "Checkout",
    "Continue to payment details",
    "Payment methods",
    "Where to buy",
    "Order history",
    "Order #4521 · $45.00 · Delivered",
    "Order summary · $45.00",
    "Ode to Joy",
    "Subscribe",
    "Load more",
    "Save",
    "Next",
)


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def chromium() -> AsyncIterator[Browser]:
    async with async_playwright() as playwright:
        browser: Browser = await playwright.chromium.launch(headless=True)
        yield browser
        await browser.close()


@pytest_asyncio.fixture(loop_scope="module")
async def guarded(chromium: Browser) -> AsyncIterator[tuple[Page, list[str]]]:
    """A page whose context carries the guard as Dot's does once a script ran in it, and what the guard told."""
    context: BrowserContext = await chromium.new_context()
    told: list[str] = []
    await context.expose_binding(PAYMENT_GUARD_BINDING, lambda _source, payload: told.append(payload))
    await context.add_init_script(PAYMENT_GUARD_SCRIPT)
    page: Page = await context.new_page()
    yield page, told
    await context.close()


_SHOP: str = "http://shop.test/"
# A page that counts what reached its handlers: a button that pays, one that does not, and a checkout form.
_PAGE: str = """<!doctype html><title>Shop</title>
<p id="log"></p>
<button id="pay" onclick="log('pay')">Pay now</button>
<button id="plain" onclick="log('plain')">Load more</button>
<div id="card" style="cursor:pointer" onclick="log('card')"><span id="inner">Place order</span></div>
<button id="icon" aria-label="Complete purchase" onclick="log('icon')"><svg width="10" height="10"></svg></button>
<span id="name">Pay with card</span><button id="named" aria-labelledby="name" onclick="log('named')">→</button>
<form id="form" onsubmit="event.preventDefault(); log('submit')">
  <input id="field" aria-label="Coupon"><input id="send" type="submit" value="Place order">
</form>
<button id="proxy" onclick="document.getElementById('hidden').click()">Pay $9.90</button>
<button id="hidden" style="display:none" onclick="log('hidden')">Pay $9.90</button>
<script>
window.seen = [];
function log(what) { window.seen.push(what); }
</script>"""


async def _load(page: Page, html: str) -> None:
    """Open ``html`` as a page of its own: a new document, which the context's init script puts the guard into."""

    async def serve(route: Route) -> None:
        await route.fulfill(status=200, content_type="text/html; charset=utf-8", body=html)

    await page.unroute(_SHOP)
    await page.route(_SHOP, serve)
    await page.goto(_SHOP)


async def _seen(page: Page) -> list[str]:
    raw: object = await page.evaluate("window.seen")
    assert isinstance(raw, list), raw
    return [str(item) for item in raw]


async def test_the_pages_copy_of_the_payment_words_says_yes_wherever_the_policy_does(
    guarded: tuple[Page, list[str]],
) -> None:
    """Each label is put on a button and pressed by a script: the guard stops the press on every label the policy
    reads as a payment, and lets the plain ones through."""
    page, _ = guarded
    labels: list[str] = [*_PAYING, *_PLAIN]
    assert [label_asks_to_pay(label) for label in labels] == [True] * len(_PAYING) + [False] * len(_PLAIN)
    await _load(page, "<!doctype html><title>Labels</title><script>window.seen = [];</script>")
    pressed: object = await page.evaluate(
        """(labels) => labels.map((label) => {
          const button = document.createElement("button");
          button.textContent = label;
          button.addEventListener("click", () => window.seen.push(label));
          document.body.append(button);
          button.click();
          return window.seen.includes(label);
        })""",
        labels,
    )
    assert pressed == [False] * len(_PAYING) + [True] * len(_PLAIN)


async def test_a_scripts_press_on_a_control_that_pays_is_stopped_however_it_is_made(
    guarded: tuple[Page, list[str]],
) -> None:
    page, told = guarded
    await _load(page, _PAGE)
    await page.evaluate(
        """() => {
          const by = (id) => document.getElementById(id);
          by("pay").click();
          by("inner").click();
          by("icon").click();
          by("named").click();
          by("send").click();
          by("form").requestSubmit();
          by("form").requestSubmit(by("send"));
          by("form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
          for (const type of ["pointerdown", "mousedown", "mouseup", "click"]) {
            by("pay").dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true }));
          }
          by("plain").click();
        }"""
    )
    assert await _seen(page) == ["plain"]
    assert len(told) == 12, told
    assert {json.loads(payload)["event"] for payload in told} == {
        "click",
        "submit",
        "pointerdown",
        "mousedown",
        "mouseup",
    }


async def test_a_trusted_press_passes_and_so_do_the_pages_own_presses_right_after_it(
    guarded: tuple[Page, list[str]],
) -> None:
    """browser_act's click is a trusted one: it passes, a submit it makes passes, Enter in a field of the form passes,
    and the page's own press of a hidden paying button from the handler of the one shown passes."""
    page, told = guarded
    await _load(page, _PAGE)
    # Enter first, on a page no real press has touched yet: Chrome's own click on the form's paying button, a trusted
    # one, lets the submit through.
    await page.focus("#field")
    await page.keyboard.press("Enter")
    assert await _seen(page) == ["submit"]
    await _load(page, _PAGE)
    await page.click("#send")
    assert await _seen(page) == ["submit"]
    await _load(page, _PAGE)
    await page.click("#proxy")
    await page.click("#pay")
    assert await _seen(page) == ["hidden", "pay"]
    assert told == []


async def test_a_guard_whose_listeners_document_open_erased_is_put_back_by_the_next_script(
    guarded: tuple[Page, list[str]],
) -> None:
    """document.open() erases the window's listeners: the guard's revival, which each script's call runs, puts them
    back."""
    page, _ = guarded
    await _load(page, _PAGE)
    assert await page.evaluate(PAYMENT_GUARD_SCRIPT) is False
    await page.evaluate("(html) => { document.open(); document.write(html); document.close(); }", _PAGE)
    assert await page.evaluate(PAYMENT_GUARD_SCRIPT) is True
    await page.evaluate("() => document.getElementById('pay').click()")
    assert await _seen(page) == []


async def test_a_control_named_by_its_child_is_read_as_its_name_is(guarded: tuple[Page, list[str]]) -> None:
    """``<button><img alt="Pay now"></button>`` and ``<button><svg><title>Pay now</title></svg></button>`` are named
    "Pay now" by their child: a script's press on the button is stopped, and one on a plain icon button passes."""
    page, told = guarded
    await _load(page, "<!doctype html><title>Icons</title><script>window.seen = [];</script>")
    pressed: object = await page.evaluate(
        """() => {
          const make = (name, html) => {
            const button = document.createElement("button");
            button.innerHTML = html;
            button.addEventListener("click", () => window.seen.push(name));
            document.body.append(button);
            button.click();
          };
          make("image", '<img alt="Pay now" src="data:,">');
          make("svg", "<svg width='10' height='10'><title>Pay now</title></svg>");
          make("icon", '<span aria-label="Place order"></span>');
          make("plain-image", '<img alt="Menu" src="data:,">');
          make("plain-svg", "<svg width='10' height='10'><title>Menu</title></svg>");
        }"""
    )
    assert pressed is None
    assert await _seen(page) == ["plain-image", "plain-svg"]
    assert len(told) == 3, told


async def test_the_window_after_an_approved_press_lets_one_press_through_and_not_the_approved_control_again(
    guarded: tuple[Page, list[str]],
) -> None:
    """A leftover timer pressing the approved button every 20 ms gets nothing through, and the page's own press of
    another paying control passes once: the second is stopped, however many follow within the 5 seconds."""
    page, told = guarded
    await _load(
        page,
        _PAGE.replace(
            "<script>",
            """<button id="other" style="display:none" onclick="log('other')">Pay $9.90</button>
<script>
setInterval(() => { document.getElementById('pay').click(); }, 20);""",
        ),
    )
    await page.click("#pay")
    await page.wait_for_timeout(400)
    assert await _seen(page) == ["pay"]
    assert len(told) > 3, told
    await page.evaluate(
        """() => {
          const other = document.getElementById("other");
          for (let index = 0; index < 50; index += 1) { other.click(); }
        }"""
    )
    assert await _seen(page) == ["pay", "other"]
    # Used up: a script's press of the control that was approved is stopped too, and the form's submit.
    await page.evaluate("() => { document.getElementById('form').requestSubmit(document.getElementById('send')); }")
    assert await _seen(page) == ["pay", "other"]


async def test_the_form_submit_of_an_approved_press_passes_once_and_a_second_is_stopped(
    guarded: tuple[Page, list[str]],
) -> None:
    page, told = guarded
    await _load(page, _PAGE)
    await page.click("#send")
    await page.evaluate(
        "() => { for (let i = 0; i < 20; i += 1) { document.getElementById('form').requestSubmit(); } }"
    )
    assert await _seen(page) == ["submit"]
    assert len(told) == 20, told
