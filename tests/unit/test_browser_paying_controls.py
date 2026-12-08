"""The controls of a page that keep a script off it (item 2976): those whose press the payment detector of
``browser_act`` flags as financial, read from an AI snapshot's lines."""

from dotagent.browser.safety import paying_controls
from dotagent.browser.snapshot import parse_snapshot
from dotagent.policy.elements import Element


def test_a_control_that_pays_is_found_once_in_the_pages_order() -> None:
    lines = parse_snapshot(
        '- heading "Checkout" [level=1] [ref=e1]\n'
        '- textbox "Card number" [ref=e2]\n'
        "- generic [ref=e3] [cursor=pointer]: Pay now\n"
        '- button "Place order" [ref=e4]\n'
        '- button "Place order" [ref=e5]\n'
    )
    assert paying_controls(lines) == (
        Element(role="generic", name="Pay now"),
        Element(role="button", name="Place order"),
    )


def test_an_ordinary_page_prose_about_a_purchase_and_a_card_field_hold_no_control_that_pays() -> None:
    lines = parse_snapshot(
        "- paragraph [ref=e1]: Buy now and pay later, as your purchase allows.\n"
        '- link "Proceed to checkout" [ref=e2]\n'
        '- button "Save" [ref=e3]\n'
        '- textbox "Card number" [ref=e4]\n'
        '- button "Pay now"\n'
    )
    assert paying_controls(lines) == ()
