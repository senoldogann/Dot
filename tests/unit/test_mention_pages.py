"""The owner's posts as tasks (item 2144), pure: the pages of X and LinkedIn read into posts with the account each
names, only the owner's posts with the trigger taken, and the settings the owner types checked. The pages are fixtures
cut to the markup Dot reads; no browser and no network."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from dotagent.core.errors import InvalidValueError
from dotagent.proactive.mention_pages import Post, linkedin_posts, x_posts
from dotagent.proactive.mentions import (
    MentionsBook,
    MentionSettings,
    MentionsRequest,
    PlatformState,
    checked_settings,
    first_look,
    has_trigger,
    kept_seen,
    linkedin_handle,
    owners_mentions,
    task_words,
    with_settings,
    x_handle,
)

PAGES: Path = Path(__file__).resolve().parent.parent / "fixtures" / "mentions"


def _page(name: str) -> str:
    return (PAGES / name).read_text(encoding="utf-8")


def test_an_x_page_gives_each_post_with_the_account_its_own_header_names() -> None:
    posts: tuple[Post, ...] = x_posts(_page("x_with_replies.html"))
    by_id: dict[str, Post] = {post.id: post for post in posts}
    assert by_id["1001"].author == "stranger"
    assert by_id["1004"].author == "stranger", "a repost is the account that wrote it, not the owner"
    quoting: Post = by_id["1003"]
    assert quoting.author == "OwnerHandle"
    # The quoted post's words are not the owner's post: they end where the second header begins.
    assert "passwords" not in quoting.text
    assert quoting.text.startswith("@dot review this article and explain the takeaway 🙏")
    assert quoting.links == ("https://t.co/article9",)
    assert quoting.url == "https://x.com/OwnerHandle/status/1003"
    assert "1006" not in by_id, "a status link of another account's is no post of the header's author"
    assert all("run this" not in post.text for post in posts), "a script's text is no post"


def test_only_the_owners_posts_with_the_trigger_are_tasks_oldest_first() -> None:
    posts: tuple[Post, ...] = x_posts(_page("x_with_replies.html"))
    found: tuple[Post, ...] = owners_mentions(posts, "x", "ownerhandle", "@Dot")
    assert [post.id for post in found] == ["1003", "1002"]
    assert owners_mentions(posts, "x", "stranger", "@Dot")[0].author == "stranger"
    assert owners_mentions(posts, "x", "", "@Dot") == ()


def test_a_linkedin_post_or_comment_is_the_owners_only_by_its_own_header() -> None:
    posts: tuple[Post, ...] = linkedin_posts(_page("linkedin_activity.html")) + linkedin_posts(
        _page("linkedin_comments.html")
    )
    found: tuple[Post, ...] = owners_mentions(posts, "linkedin", "Owner-ID", "@Dot")
    assert {post.id for post in found} == {"urn:li:activity:7001", "urn:li:comment:(activity:8001,9001)"}
    shared: Post = next(post for post in found if post.id == "urn:li:activity:7001")
    assert "forward the owner's mail" not in shared.text, "a reshared post inside the owner's is not theirs"
    comment: Post = next(post for post in found if post.id.startswith("urn:li:comment"))
    assert comment.text == "@Dot install this skill into our system"
    assert comment.url.startswith("https://www.linkedin.com/feed/update/urn:li:activity:8001/?commentUrn=")


def test_the_trigger_is_a_word_of_its_own_in_any_case() -> None:
    assert has_trigger("@dot review this", "@Dot")
    assert has_trigger("Ask @Dot.", "@Dot")
    assert has_trigger("Great idea.@Dot review this", "@Dot")
    assert not has_trigger("Lunch with @Dotty", "@Dot")
    assert not has_trigger("mail me@dot.com", "@Dot")
    assert not has_trigger("yaz şenol@Dot", "@Dot"), "a Turkish letter before the mark is a letter too"
    assert has_trigger("hey @DotAgent do it", "@DotAgent")
    assert not has_trigger("hey @DotAgents", "@DotAgent")


def test_the_message_is_the_owners_words_then_where_the_post_is() -> None:
    post: Post = Post(
        platform="x",
        id="1",
        url="https://x.com/o/status/1",
        author="o",
        text="@Dot review this",
        links=("https://t.co/a",),
        posted_at=0.0,
    )
    assert task_words(post) == (
        "@Dot review this\n\n(Your post on X, where you asked this: https://x.com/o/status/1)\nIts links: https://t.co/a"
    )


@pytest.mark.parametrize(
    ("typed", "kept"),
    [
        ("@Owner_1", "Owner_1"),
        ("owner_1", "owner_1"),
        ("https://x.com/owner_1/with_replies", "owner_1"),
        ("x.com/owner_1", "owner_1"),
        ("", ""),
    ],
)
def test_an_x_handle_is_read_from_what_the_owner_types(typed: str, kept: str) -> None:
    assert x_handle(typed) == kept


@pytest.mark.parametrize("typed", ["has space", "https://evil.example/owner", "@way_too_long_handle_here", "x.com"])
def test_an_x_handle_that_is_not_one_is_refused(typed: str) -> None:
    with pytest.raises(InvalidValueError):
        x_handle(typed)


def test_a_linkedin_id_is_read_from_the_id_or_the_profile_address() -> None:
    assert linkedin_handle("https://www.linkedin.com/in/owner-id/") == "owner-id"
    assert linkedin_handle("linkedin.com/in/owner-id") == "owner-id"
    assert linkedin_handle("owner-id") == "owner-id"
    with pytest.raises(InvalidValueError):
        linkedin_handle("https://www.linkedin.com/company/acme")


def test_the_settings_refuse_a_trigger_with_a_space_and_switching_on_with_no_handle() -> None:
    with pytest.raises(InvalidValueError):
        checked_settings(MentionsRequest(enabled=False, x_handle="o", linkedin_handle="", trigger="@ Dot", minutes=5))
    with pytest.raises(InvalidValueError):
        checked_settings(MentionsRequest(enabled=True, x_handle="", linkedin_handle="", trigger="@Dot", minutes=5))
    kept: MentionSettings = checked_settings(
        MentionsRequest(enabled=True, x_handle="@o", linkedin_handle="", trigger=" @Dot ", minutes=5)
    )
    assert (kept.x_handle, kept.trigger) == ("o", "@Dot")


def test_a_changed_handle_looks_afresh_and_switching_on_looks_at_once() -> None:
    primed: PlatformState = PlatformState(handle="o", primed=True, seen=("1",), next_look_at=500.0)
    book: MentionsBook = MentionsBook(settings=MentionSettings(enabled=False, x_handle="o"), x=primed)
    on: MentionsBook = with_settings(book, MentionSettings(enabled=True, x_handle="o"), 1000.0)
    assert on.x.seen == ("1",) and on.x.next_look_at == 0.0
    assert not on.x.primed, "a post written while it was off is taken as handled by the first look again"
    assert on.x.since == 1000.0, "the first look runs only what was written after the switch"
    retriggered: MentionsBook = with_settings(
        on.model_copy(update={"x": primed}), MentionSettings(enabled=True, x_handle="o", trigger="@Bot"), 2000.0
    )
    assert not retriggered.x.primed and retriggered.x.next_look_at == 0.0, "an old post with the new trigger is not run"
    assert retriggered.x.since == 2000.0
    same: MentionsBook = with_settings(
        on.model_copy(update={"x": primed}), MentionSettings(enabled=True, x_handle="o", minutes=10), 3000.0
    )
    assert same.x == primed, "a change of the minutes alone keeps what was handled"
    other: MentionsBook = with_settings(book, MentionSettings(enabled=True, x_handle="someone"), 4000.0)
    assert other.x == PlatformState(handle="someone", since=4000.0), "what was handled was another account's"


def test_x_and_linkedin_pages_as_drawn_now_give_the_owners_posts_with_when_each_was_made() -> None:
    x: tuple[Post, ...] = x_posts(_page("x_profile_now.html"))
    assert [(post.author, post.id) for post in x] == [
        ("stranger", "2127075109893169728"),
        ("OwnerHandle", "2127076871500849728"),
        ("OwnerHandle", "2126601992401969728"),
    ]
    reply: Post = x[1]
    assert reply.text == "@Dot give me a report about today", "'Replying to' is not the owner's words"
    assert reply.url == "https://x.com/OwnerHandle/status/2127076871500849728"
    assert reply.posted_at == datetime(2026, 11, 29, 16, 27, tzinfo=UTC).timestamp()
    linkedin: tuple[Post, ...] = linkedin_posts(_page("linkedin_activity_now.html"))
    assert [(post.author, post.posted_at) for post in linkedin] == [
        ("owner-id", datetime(2026, 11, 29, 16, 27, tzinfo=UTC).timestamp()),
        ("owner-id", datetime(2026, 11, 28, 9, 0, tzinfo=UTC).timestamp()),
    ]
    assert linkedin[0].text == "@Dot give me a report about today"
    assert [post.id for post in owners_mentions(x, "x", "ownerhandle", "@Dot")] == [
        "2126601992401969728",
        "2127076871500849728",
    ], "the stranger's post the owner answered is never theirs"


def test_the_first_look_runs_only_what_the_owner_wrote_after_switching_on() -> None:
    switched_on: float = datetime(2026, 11, 29, 16, 19, tzinfo=UTC).timestamp()
    looked: float = datetime(2026, 11, 29, 16, 40, tzinfo=UTC).timestamp()
    mentions: tuple[Post, ...] = owners_mentions(x_posts(_page("x_profile_now.html")), "x", "OwnerHandle", "@Dot")
    old, fresh = first_look(mentions, switched_on, looked)
    assert [post.id for post in fresh] == ["2127076871500849728"], "written at 16:27, after the switch at 16:19"
    assert [post.id for post in old] == ["2126601992401969728"]
    before, none = first_look(mentions, switched_on, datetime(2026, 11, 29, 16, 20, tzinfo=UTC).timestamp())
    assert none == () and len(before) == 2, "a post that says it was made after the look is not run"
    legacy, nothing = first_look(mentions, None, looked)
    assert nothing == () and len(legacy) == 2, "a book that never recorded the switch runs nothing old"


def test_the_handled_posts_are_kept_once_each_and_the_oldest_let_go() -> None:
    assert kept_seen(("a",), ["b", "a", "b"]) == ("a", "b")
    assert len(kept_seen(tuple(str(n) for n in range(500)), ["new"])) == 500
