"""A post card's share (item 2356): the press is the claim, every move a compare-and-set, a share a stopped daemon left
at work may have been posted, and the checks that a draft may go and that a page shows the post it went as."""

import time
from pathlib import Path

import pytest

from dotagent.core.errors import RunConflict
from dotagent.posts.shares import (
    PLATFORMS,
    STOPPED_WHILE_SHARING,
    compose_address,
    composer_page,
    hidden_characters,
    next_due,
    permalink_problem,
    settled_data,
    text_shown,
)
from dotagent.store.db import Store
from dotagent.store.models import PostShareRecord, RunRecord, ThreadRecord

TEXT: str = "Shipping today: Dot shares a post card.\nRead more https://example.com/a/very/long/path"


def _share(run: RunRecord, event_id: int, state: str) -> PostShareRecord:
    now: float = time.time()
    return PostShareRecord.model_validate(
        {
            "id": f"shr_{event_id}_{state}",
            "run_id": run.id,
            "event_id": event_id,
            "card_index": 0,
            "thread_id": run.thread_id,
            "platform": "x",
            "handle": "owner",
            "text": TEXT,
            "reply_to_url": None,
            "state": state,
            "due_at": now,
            "share_run_id": None,
            "url": None,
            "error": None,
            "created_at": now,
            "updated_at": now,
        }
    )


async def test_a_share_moves_only_from_where_it_stands(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.sqlite3", tmp_path / "shots")
    try:
        thread: ThreadRecord = await store.create_thread("Posts", "test")
        run: RunRecord = await store.create_run(
            thread.id, "Draft posts", "task", "m:m", None, "test", "medium", "standard", None, "ask", False, None, None
        )
        share: PostShareRecord = _share(run, 7, "queued")
        assert await store.claim_post_share(share)
        # A second press of the same card, here or on another screen, keeps nothing.
        assert not await store.claim_post_share(_share(run, 7, "discarded"))
        assert await store.last_share_due("x") == share.due_at

        begun: PostShareRecord = await store.begin_post_share(share.id)
        assert begun.state == "sharing"
        with pytest.raises(RunConflict):
            await store.begin_post_share(share.id)
        with pytest.raises(RunConflict):
            await store.drop_queued_share(share.id)
        # A chat that was busy gives it back; then it begins again and its run is named once.
        assert (await store.requeue_post_share(share.id)).state == "queued"
        await store.begin_post_share(share.id)
        assert (await store.set_post_share_run(share.id, "run_share")).share_run_id == "run_share"
        assert (await store.post_share_of_run("run_share")) is not None
        # Only the run that shares it marks it shared.
        with pytest.raises(RunConflict):
            await store.mark_post_shared(share.id, "run_other", "https://x.com/owner/status/1")
        shared: PostShareRecord = await store.mark_post_shared(share.id, "run_share", "https://x.com/owner/status/1")
        assert (shared.state, shared.url) == ("shared", "https://x.com/owner/status/1")
        assert settled_data(shared)["status"] == "published"
        assert settled_data(shared)["text"] == TEXT
        with pytest.raises(RunConflict):
            await store.move_post_share(share.id, ("failed",), "queued", None, None)

        # A share left sharing by a stopped daemon may have been posted.
        left: PostShareRecord = _share(run, 8, "queued")
        await store.claim_post_share(left)
        await store.begin_post_share(left.id)
        settled: list[PostShareRecord] = await store.settle_unsettled_shares(STOPPED_WHILE_SHARING)
        assert [(one.id, one.state, one.error) for one in settled] == [(left.id, "unknown", STOPPED_WHILE_SHARING)]

        # Queued ones go back to the draft: the row is gone.
        waiting: PostShareRecord = _share(run, 9, "queued")
        await store.claim_post_share(waiting)
        assert [one.id for one in await store.drop_queued_shares(time.time() + 1)] == [waiting.id]
        assert await store.post_share_of_card(9, 0) is None

        # A chat's shares go with it.
        await store.finish_run(run.id, "done", "ok")
        await store.delete_threads([thread.id])
        assert await store.post_share_of_card(7, 0) is None
    finally:
        await store.close()


def test_a_post_address_is_a_post_of_the_owners_handle() -> None:
    assert permalink_problem("https://x.com/Owner/status/1867", "x", "owner") is None
    assert permalink_problem("https://twitter.com/owner/status/1867/", "x", "owner") is None
    for wrong in (
        "https://x.com/someone/status/1867",
        "https://x.com/owner/status/1867?text=other",
        "https://x.com/owner/status/1867#reply",
        "https://x.com/intent/post?text=hello",
        "http://x.com/owner/status/1867",
        "https://evil.example/owner/status/1867",
        "https://x.com/owner",
    ):
        assert permalink_problem(wrong, "x", "owner") is not None, wrong
    linkedin: str = "https://www.linkedin.com/posts/owner_shipping-today-activity-7123456789012345678-AbCd"
    assert permalink_problem(linkedin, "linkedin", "owner") is None
    assert permalink_problem(linkedin, "linkedin", "someone") is not None


def test_a_page_shows_the_words_with_its_links_shortened() -> None:
    page: str = "Owner @owner · 1m\nShipping today: Dot shares a post card. Read more example.com/a/very/lo…\n12 views"
    assert text_shown(TEXT, page)
    assert not text_shown(TEXT.replace("today", "tomorrow"), page)
    assert not text_shown("Read more https://example.com Shipping today", page)


def test_hidden_characters_and_spacing() -> None:
    assert hidden_characters("Line one\nLine two 👩\u200d💻") == ()
    assert hidden_characters("Pay here \u202egnp.exe") == ("U+202E",)
    assert hidden_characters("a\u200bb\tc") == ("U+200B", "U+0009")
    assert next_due(100.0, None, 1800.0) == 100.0
    assert next_due(100.0, 50.0, 1800.0) == 1850.0
    assert next_due(5000.0, 50.0, 1800.0) == 5000.0
    assert compose_address("x", "owner", "a b&c", None) == "https://x.com/intent/post?text=a%20b%26c"
    assert (
        compose_address("x", "owner", "hi", "https://x.com/them/status/42")
        == "https://x.com/intent/post?in_reply_to=42&text=hi"
    )
    assert compose_address("linkedin", "owner", "hi", "https://www.linkedin.com/posts/them_x-activity-1-a") is None


def _tags(word: str) -> str:
    return "".join(chr(0xE0000 + ord(letter)) for letter in word)


def test_invisible_text_is_found_outside_an_emoji() -> None:
    """The joiner, VS-16 and the tags pass only as parts of an emoji; anywhere else they can carry words nobody sees
    (item 2356's review). ``tests/js/posts.test.js`` and the phone's ``PostShareTests`` hold the same cases."""
    for shown in (
        "Family 👨‍👩‍👧, a coder 🧑🏽‍💻, a flag 🏳️‍🌈",
        "A heart ❤️, a key 1️⃣, a shout ‼️, a shake 🙂‍↔️",
        f"England 🏴{_tags('gbeng')}\U000e007f and Wales 🏴{_tags('gbwls')}\U000e007f",
    ):
        assert hidden_characters(shown) == (), shown
    assert hidden_characters(f"hi{_tags('hi')}") == ("U+E0068", "U+E0069")
    assert hidden_characters(f"🏴{_tags('ox')}\U000e007f") == ("U+E006F", "U+E0078", "U+E007F")
    assert hidden_characters("a︀ b\U000e0100 c️ ❤︎ 1️") == ("U+FE00", "U+E0100", "U+FE0F", "U+FE0E")
    assert hidden_characters("a‍b") == ("U+200D",)
    assert hidden_characters("‍👩") == ("U+200D",)
    assert hidden_characters("👩‍") == ("U+200D",)


def test_a_draft_of_links_alone_is_shown_only_with_its_links() -> None:
    link: str = "https://www.example.com/a/very/long/path"
    assert text_shown(link, "Owner @owner\nexample.com/a/very/lo…\n3 views")
    assert text_shown(link, f"Owner @owner\n{link}")
    assert not text_shown(link, "Owner @owner\nAnother post of mine\n3 views")
    assert not text_shown(link, "Owner @owner\nexample.com/other…")
    assert not text_shown(link, "Owner @owner\nexample.com…")


async def test_a_share_tried_again_starts_its_day_again(tmp_path: Path) -> None:
    store: Store = await Store.open(tmp_path / "dot.sqlite3", tmp_path / "shots")
    try:
        thread: ThreadRecord = await store.create_thread("Posts", "test")
        run: RunRecord = await store.create_run(
            thread.id, "Draft posts", "task", "m:m", None, "test", "medium", "standard", None, "ask", False, None, None
        )
        two_days_ago: float = time.time() - 2 * 86_400.0
        old: PostShareRecord = _share(run, 11, "failed").model_copy(
            update={"created_at": two_days_ago, "updated_at": two_days_ago}
        )
        await store.claim_post_share(old)
        await store.move_post_share(old.id, ("failed",), "queued", None, time.time())
        assert await store.drop_queued_shares(time.time() - 86_400.0) == []
        assert [one.id for one in await store.drop_queued_shares(time.time() + 1)] == [old.id]
    finally:
        await store.close()


def test_each_platform_knows_its_posts_and_its_composer() -> None:
    """Item 2357: the platforms beyond X and LinkedIn, a Mastodon account on its own instance."""
    assert (
        permalink_problem("https://bsky.app/profile/owner.bsky.social/post/3kabc", "bluesky", "owner.bsky.social")
        is None
    )
    assert permalink_problem("https://www.threads.net/@owner/post/C1a_b-2", "threads", "owner") is None
    assert permalink_problem("https://www.facebook.com/owner.page/posts/pfbid02abc", "facebook", "owner.page") is None
    assert permalink_problem("https://www.instagram.com/owner/p/C1abc", "instagram", "owner") is None
    assert permalink_problem("https://mastodon.social/@owner/113456", "mastodon", "owner@mastodon.social") is None
    assert permalink_problem("https://fosstodon.org/@owner/113456", "mastodon", "owner@mastodon.social") is not None
    assert permalink_problem("https://mastodon.social/@other/113456", "mastodon", "owner@mastodon.social") is not None
    assert compose_address("mastodon", "owner@mastodon.social", "hi", None) == "https://mastodon.social/share?text=hi"
    assert compose_address("bluesky", "owner.bsky.social", "hi", None) == "https://bsky.app/intent/compose?text=hi"
    assert compose_address("facebook", "owner.page", "hi", None) is None
    assert composer_page("mastodon", "owner@mastodon.social", None) == "https://mastodon.social/home"
    assert not PLATFORMS["instagram"].takes_text_alone
