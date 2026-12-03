"""``MeetPage`` drives a local stand-in for Google Meet's page in a real headless Chromium (item 1138):
join, captions rewritten and added, chat in and out, leave. No network, no model."""

import asyncio
from collections.abc import AsyncIterator

import pytest
import pytest_asyncio
from meet_stand_in import serve_stand_in
from playwright.async_api import Browser, Page, async_playwright
from pydantic import JsonValue

from dotagent.meetings.meet import MeetPage, MeetPageError, meeting_address
from dotagent.meetings.transcript import CaptionBook, fold_page, new_chat
from dotagent.meetings.types import MeetingLine, PageBatch

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def browser() -> AsyncIterator[Browser]:
    async with async_playwright() as playwright:
        chromium: Browser = await playwright.chromium.launch(headless=True)
        yield chromium
        await chromium.close()


async def settle() -> None:
    # The page script reads the page 30 ms after a change.
    await asyncio.sleep(0.2)


async def test_a_meeting_is_joined_read_posted_in_and_left(browser: Browser) -> None:
    with serve_stand_in() as address:
        page: Page = await browser.new_page()
        meet: MeetPage = MeetPage(page)
        await meet.open(address)
        assert await meet.state() == "joining"

        assert await meet.prepare("Dot") == "waiting"
        assert await page.evaluate("window.guestName") == "Dot"
        for _ in range(40):
            if await meet.state() == "in_call":
                break
            await asyncio.sleep(0.1)
        assert await meet.state() == "in_call"

        assert not await meet.captions_on()
        await meet.turn_captions_on()
        assert await meet.captions_on()
        await meet.watch()
        await meet.watch()  # a second call installs nothing more

        book: CaptionBook = CaptionBook(open={}, changed_at={}, done={})
        lines: list[MeetingLine] = []

        # Ana's block is rewritten three times between two drains; a drain gives the blocks on the page as they stand.
        for words in ("Hello", "Hello every", "Hello everyone, welcome"):
            await page.evaluate("([w]) => window.standIn.caption(1, 'Ana', w)", [words])
            await settle()
        await page.evaluate("() => window.standIn.caption(2, 'Bo', 'Thanks')")
        await settle()
        batch: PageBatch = await meet.drain()
        assert [(c.speaker, c.text) for c in batch.captions] == [("Ana", "Hello everyone, welcome"), ("Bo", "Thanks")]
        assert batch.vanished == ()
        book, out = fold_page(book, batch.captions, batch.vanished, 10.0, 1.0)
        assert out == ()
        # The blocks stay on the page and do not change: they settle, once, with their last words.
        batch = await meet.drain()
        assert len(batch.captions) == 2
        book, out = fold_page(book, batch.captions, batch.vanished, 12.0, 1.0)
        lines.extend(out)
        assert [(line.speaker, line.text) for line in lines] == [
            ("Ana", "Hello everyone, welcome"),
            ("Bo", "Thanks"),
        ]
        book, out = fold_page(book, batch.captions, batch.vanished, 14.0, 1.0)
        assert out == ()  # never twice
        # A block that comes and leaves the page between two drains is kept with its last words.
        await page.evaluate("() => window.standIn.caption(3, 'Cy', 'Bye')")
        await settle()
        await page.evaluate("() => window.standIn.drop(3)")
        await settle()
        batch = await meet.drain()
        assert [(c.speaker, c.text) for c in batch.vanished] == [("Cy", "Bye")]
        book, out = fold_page(book, batch.captions, batch.vanished, 20.0, 5.0)
        assert [(line.speaker, line.text) for line in out] == [("Cy", "Bye")]

        # A chat message from someone comes once.
        await page.evaluate("() => window.standIn.chat('Dee', 'Please share the link')")
        await settle()
        first: PageBatch = await meet.drain()
        known, chat_lines = new_chat(frozenset(), first.chat)
        assert [(line.speaker, line.text) for line in chat_lines] == [("Dee", "Please share the link")]
        _, again = new_chat(known, first.chat)
        assert again == ()
        assert first.dropped == 0

        # Dot's own post shows in the chat region.
        await meet.post("hello")
        assert "hello" in await page.locator('div[aria-live="polite"]').inner_text()

        await meet.leave()
        assert await meet.state() == "ended"
        await page.close()


async def test_remounting_the_chat_emits_only_the_appended_message(browser: Browser) -> None:
    page: Page = await browser.new_page()
    try:
        await page.set_content(
            '<div aria-live="polite"><div><b>Dee</b><span>Same words</span></div>'
            "<div><b>Dee</b><span>Same words</span></div></div>"
        )
        meet: MeetPage = MeetPage(page)
        await meet.watch()
        first: PageBatch = await meet.drain()
        assert [row.text for row in first.chat] == ["Same words", "Same words"]

        await page.evaluate("""() => {
            const panel = document.querySelector('[aria-live="polite"]');
            const next = panel.cloneNode(true);
            for (const row of next.children) { delete row.dataset.dotKey; }
            next.insertAdjacentHTML('beforeend', '<div><b>Dee</b><span>Same words</span></div>');
            panel.replaceWith(next);
        }""")
        await settle()
        remounted: PageBatch = await meet.drain()
        assert [row.text for row in remounted.chat] == ["Same words"]
        assert remounted.chat[0].key not in {row.key for row in first.chat}
    finally:
        await page.close()


async def test_a_page_without_the_toggles_is_not_joined(browser: Browser) -> None:
    page: Page = await browser.new_page()
    await page.set_content("<button>Ask to join</button>")
    with pytest.raises(MeetPageError):
        await MeetPage(page).prepare("Dot")
    await page.close()


async def test_a_toggle_Meet_labels_otherwise_is_refused_and_the_page_labels_are_told(browser: Browser) -> None:
    with serve_stand_in() as address:
        page: Page = await browser.new_page()
        meet: MeetPage = MeetPage(page)
        await meet.open(address)
        await page.evaluate(
            "() => document.querySelector('[aria-label^=\"Turn off microphone\"]')"
            ".setAttribute('aria-label', 'Mikrofonu kapat (ctrl + d)')"
        )
        with pytest.raises(MeetPageError) as refused:
            await meet.prepare("Dot")
        labels: JsonValue = refused.value.context["page_labels"]
        assert isinstance(labels, list)
        assert "Mikrofonu kapat (ctrl + d)" in labels
        await page.close()


async def test_the_labels_a_failed_look_tells_are_cut_and_a_gone_page_tells_none(browser: Browser) -> None:
    page: Page = await browser.new_page()
    await page.set_content('<button aria-label="a\n\u202eb' + "x" * 300 + '">Ask to join</button>')
    meet: MeetPage = MeetPage(page)
    with pytest.raises(MeetPageError) as refused:
        await meet.prepare("Dot")
    labels: JsonValue = refused.value.context["page_labels"]
    assert isinstance(labels, list) and len(labels) == 1
    label: JsonValue = labels[0]
    assert isinstance(label, str) and len(label) == 120 and label.startswith("a  bxx")
    await page.close()
    assert await meet._labels_seen() == []


async def test_an_address_of_another_host_is_refused() -> None:
    assert meeting_address("https://meet.google.com/abc-defg-hij?authuser=1") == "https://meet.google.com/abc-defg-hij"
    with pytest.raises(MeetPageError):
        meeting_address("https://evil.example/abc-defg-hij")
