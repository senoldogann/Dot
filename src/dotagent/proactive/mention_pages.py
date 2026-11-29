"""The owner's own posts as the pages of X and LinkedIn show them (item 2144): the HTML Dot's browser read, after the
page's scripts ran, made into :class:`Post` records, each with the account that wrote it as the page's own markup
names it. Pure: no browser, no network, so the tests read fixtures.

A post is read only when its author is plain: the account a post names in its header (on X the ``/handle`` link in the
``User-Name`` block, on LinkedIn the ``/in/<id>`` link of the actor or the comment's author). A post another account
wrote (a repost, the post the owner answered, a quoted post) carries that account and is told apart by the caller; its
words are never taken as the owner's. A quoted post or a reshared one sits inside the owner's: only the words before
the second author's header are the post's own."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Literal
from urllib.parse import quote, unquote

from dotagent.core.types import FrozenModel

type Platform = Literal["x", "linkedin"]

# X's handles (1 to 15 letters, digits or underscores) and its post links.
_X_PROFILE: re.Pattern[str] = re.compile(r"^/([A-Za-z0-9_]{1,15})/?$")
_X_STATUS: re.Pattern[str] = re.compile(r"^/([A-Za-z0-9_]{1,15})/status/([0-9]{1,25})/?$")
# A LinkedIn profile link, absolute or not, and the public id in it.
_LINKEDIN_PROFILE: re.Pattern[str] = re.compile(
    r"^(?:https?://(?:[a-z]{2,3}\.)?linkedin\.com)?/in/([^/?#]+)/?(?:[?#].*)?$"
)
_LINKEDIN_ACTIVITY: re.Pattern[str] = re.compile(r"^urn:li:activity:([0-9]{1,25})$")
_LINKEDIN_COMMENT: re.Pattern[str] = re.compile(r"^urn:li:comment:\(activity:([0-9]{1,25}),([0-9]{1,25})\)$")
# The elements that hold no text a reader sees.
_SILENT: frozenset[str] = frozenset({"script", "style", "noscript", "template", "svg"})
# The elements HTML closes by themselves.
_VOID: frozenset[str] = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
)
# The element whose coming says a page has drawn what it lists (a post, a comment, or the words of an empty list): X and
# LinkedIn fetch a profile's posts with scripts seconds after the page parsed (item 2181).
READY_SELECTORS: dict[Platform, str] = {
    "x": 'article[data-testid="tweet"], [data-testid="emptyState"]',
    "linkedin": '[data-urn^="urn:li:activity:"], article[data-id^="urn:li:comment:"], .artdeco-empty-state',
}
# X's status ids and LinkedIn's activity and comment ids carry the moment they were made in their bits above the 22nd:
# milliseconds since X's epoch (2010-11-04) and since 1970.
_ID_TIME_SHIFT: int = 22
_X_EPOCH_MS: int = 1288834974657
_SPACES: re.Pattern[str] = re.compile(r"[ \t\r\f\v]+")
_BLANK_LINES: re.Pattern[str] = re.compile(r"\n\s*\n+")


class Post(FrozenModel):
    """A post or a comment as its page shows it: ``id`` the platform's own (X's status number, LinkedIn's urn), ``url``
    where it is read, ``author`` the account its header names (an X handle or a LinkedIn public id, as the link writes
    it), ``text`` its own words, ``links`` the addresses its words link to and ``posted_at`` when it was made, read from
    its id (seconds since 1970)."""

    platform: Platform
    id: str
    url: str
    author: str
    text: str
    links: tuple[str, ...]
    posted_at: float


def x_posted_at(status: str) -> float:
    """When the X post of ``status`` (its decimal id) was made, in seconds since 1970, read from the id itself."""
    return ((int(status) >> _ID_TIME_SHIFT) + _X_EPOCH_MS) / 1000.0


def linkedin_posted_at(number: str) -> float:
    """When the LinkedIn activity or comment of id ``number`` was made, in seconds since 1970, read from the id."""
    return (int(number) >> _ID_TIME_SHIFT) / 1000.0


@dataclass
class _Node:
    """An element of the page, with its attributes and what it holds, in the order of the page."""

    tag: str
    attrs: dict[str, str]
    children: list["_Node | str"] = field(default_factory=list)


class _Tree(HTMLParser):
    """The page as a tree of :class:`_Node`. An end tag closes the nearest open element of its name; one that closes
    none is let go, as a browser would."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root: _Node = _Node("#root", {})
        self._open: list[_Node] = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node: _Node = _Node(tag, {name: value or "" for name, value in attrs})
        self._open[-1].children.append(node)
        if tag not in _VOID:
            self._open.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._open[-1].children.append(_Node(tag, {name: value or "" for name, value in attrs}))

    def handle_endtag(self, tag: str) -> None:
        for depth in range(len(self._open) - 1, 0, -1):
            if self._open[depth].tag == tag:
                del self._open[depth:]
                return

    def handle_data(self, data: str) -> None:
        self._open[-1].children.append(data)


# Whether an element is the one looked for (an author's header, a post's words).
type _Matcher = Callable[[_Node], bool]


def _tree(html: str) -> _Node:
    parser: _Tree = _Tree()
    parser.feed(html)
    parser.close()
    return parser.root


def _walk(node: _Node) -> list[_Node]:
    """Every element under ``node``, in the order of the page (``node`` not among them)."""
    found: list[_Node] = []
    stack: list[_Node] = [child for child in reversed(node.children) if isinstance(child, _Node)]
    while stack:
        current: _Node = stack.pop()
        found.append(current)
        stack.extend(child for child in reversed(current.children) if isinstance(child, _Node))
    return found


def _has_class(node: _Node, part: str) -> bool:
    return any(part in name for name in node.attrs.get("class", "").split())


def _text(node: _Node) -> str:
    """What a reader sees of ``node``: its words, a line break for ``<br>`` and a block's end, and an image's
    alternative words (X draws an emoji as an image)."""
    pieces: list[str] = []

    def add(current: _Node) -> None:
        if current.tag in _SILENT:
            return
        if current.tag == "br":
            pieces.append("\n")
            return
        if current.tag == "img":
            pieces.append(current.attrs.get("alt", ""))
            return
        for child in current.children:
            if isinstance(child, str):
                pieces.append(child)
            else:
                add(child)
        if current.tag in ("p", "div", "li"):
            pieces.append("\n")

    add(node)
    lines: str = "\n".join(_SPACES.sub(" ", line).strip() for line in "".join(pieces).split("\n"))
    return _BLANK_LINES.sub("\n\n", lines).strip()


def _web_links(node: _Node) -> tuple[str, ...]:
    """The http and https addresses the links under ``node`` go to, each once, in the order of the page."""
    seen: list[str] = []
    for found in _walk(node):
        href: str = found.attrs.get("href", "")
        if found.tag == "a" and href.startswith(("https://", "http://")) and href not in seen:
            seen.append(href)
    return tuple(seen)


def _own_part(container: _Node, is_header: _Matcher, is_text: _Matcher) -> tuple[_Node, _Node] | None:
    """The first author header under ``container`` and the first text block that comes after it and before a second
    header (a quoted or reshared post's), or ``None`` when there is no such pair. What the first header holds is part of
    it: a link inside it that looks like a header too is not a second author."""
    header: _Node | None = None
    inside: set[int] = set()
    for node in _walk(container):
        if id(node) in inside:
            continue
        if is_header(node):
            if header is not None:
                return None
            header = node
            inside = {id(held) for held in _walk(node)}
        elif header is not None and is_text(node):
            return header, node
    return None


def x_posts(html: str) -> tuple[Post, ...]:
    """The posts of an X page (a profile's Posts or Replies): each ``article`` of ``data-testid="tweet"`` whose header
    names its author's handle and the post's own status link, with the words of its own ``tweetText``. An article whose
    status link is not its author's, or that has no words of its own, is left out."""
    posts: list[Post] = []
    for article in _walk(_tree(html)):
        if article.tag != "article" or article.attrs.get("data-testid") != "tweet":
            continue
        pair: tuple[_Node, _Node] | None = _own_part(
            article,
            lambda node: node.attrs.get("data-testid") == "User-Name",
            lambda node: node.attrs.get("data-testid") == "tweetText",
        )
        if pair is None:
            continue
        header, words = pair
        author: str | None = None
        status: str | None = None
        for link in _walk(header):
            href: str = link.attrs.get("href", "")
            if link.tag != "a":
                continue
            profile: re.Match[str] | None = _X_PROFILE.match(href)
            if profile is not None and author is None:
                author = profile.group(1)
            found: re.Match[str] | None = _X_STATUS.match(href)
            if (
                found is not None
                and status is None
                and author is not None
                and found.group(1).casefold() == author.casefold()
            ):
                status = found.group(2)
        text: str = _text(words)
        if author is None or status is None or text == "":
            continue
        posts.append(
            Post(
                platform="x",
                id=status,
                url=f"https://x.com/{author}/status/{status}",
                author=author,
                text=text,
                links=_web_links(words),
                posted_at=x_posted_at(status),
            )
        )
    return tuple(posts)


def _linkedin_author(header: _Node) -> str | None:
    for link in _walk(header):
        if link.tag != "a":
            continue
        found: re.Match[str] | None = _LINKEDIN_PROFILE.match(link.attrs.get("href", ""))
        if found is not None:
            return unquote(found.group(1))
    return None


def linkedin_posts(html: str) -> tuple[Post, ...]:
    """The posts and comments of a LinkedIn page (a profile's recent activity: posts or comments). A post is an element
    whose ``data-urn`` is an activity, its author the profile link of its actor block (``update-components-actor``), its
    words the first ``update-components-text`` after it; a comment is an ``article`` whose ``data-id`` is a comment's
    urn, its author the profile link of its meta block (``comments-comment-meta`` or ``comments-post-meta``), its words
    its ``main-content``. A reshared post inside one is another actor: it ends the post's own part."""
    posts: list[Post] = []
    for node in _walk(_tree(html)):
        activity: re.Match[str] | None = _LINKEDIN_ACTIVITY.match(node.attrs.get("data-urn", ""))
        comment: re.Match[str] | None = (
            _LINKEDIN_COMMENT.match(node.attrs.get("data-id", "")) if node.tag == "article" else None
        )
        if activity is not None:
            pair: tuple[_Node, _Node] | None = _own_part(
                node,
                lambda found: (
                    _has_class(found, "update-components-actor__container")
                    or _has_class(found, "update-components-actor__meta")
                ),
                lambda found: _has_class(found, "update-components-text"),
            )
            if pair is None:
                continue
            author: str | None = _linkedin_author(pair[0])
            urn: str = node.attrs["data-urn"]
            url: str = f"https://www.linkedin.com/feed/update/{urn}/"
            made: float = linkedin_posted_at(activity.group(1))
        elif comment is not None:
            pair = _own_part(
                node,
                lambda found: (
                    _has_class(found, "comments-comment-meta__actor") or _has_class(found, "comments-post-meta")
                ),
                lambda found: _has_class(found, "main-content"),
            )
            if pair is None:
                continue
            author = _linkedin_author(pair[0])
            urn = node.attrs["data-id"]
            url = (
                f"https://www.linkedin.com/feed/update/urn:li:activity:{comment.group(1)}/"
                f"?commentUrn={quote(urn, safe='')}"
            )
            made = linkedin_posted_at(comment.group(2))
        else:
            continue
        text: str = _text(pair[1])
        if author is None or text == "":
            continue
        posts.append(
            Post(
                platform="linkedin",
                id=urn,
                url=url,
                author=author,
                text=text,
                links=_web_links(pair[1]),
                posted_at=made,
            )
        )
    return tuple(posts)
