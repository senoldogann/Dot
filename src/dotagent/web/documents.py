"""The documents a run's ``web_fetch`` read (item 956): the ``start`` of a continuation counts in the text a result
showed, so the next part is cut from that text, not from a new download. A page read in Dot's browser because its
plain answer is a JavaScript shell would come back as the shell (a few hundred characters, or none) when downloaded
again, and a page the browser renders again may render shorter. One per run, held by the run's tool context."""

from dataclasses import dataclass

from dotagent.web.types import FetchedDocument

# How many documents a run keeps; the oldest read goes first.
KEPT_DOCUMENTS: int = 8


@dataclass(frozen=True)
class ReadableText:
    """A document as text: its title and description (pages only) and the text the parts of a result are cut from."""

    title: str
    description: str
    text: str


@dataclass(frozen=True)
class ReadDocument:
    """A document as ``web_fetch`` showed it: the answer (its body left out), its text, how many bytes the text was made
    from when the download was cut (``None`` when it was not), the line above the text that says how it was read and
    the note below it."""

    document: FetchedDocument
    readable: ReadableText
    cut_at: int | None
    lead: str
    tail: str


def without_body(document: FetchedDocument) -> FetchedDocument:
    """``document`` without the bytes it was read from, which a kept document does not need."""
    return document.model_copy(update={"body": b""})


class ReadDocuments:
    """The documents of a run by the address asked for: ``keep`` adds one (or replaces it with a newer read), ``pin``
    keeps one that another page must not push out, ``held`` gives it back, ``None`` when the run did not read it or has
    let it go."""

    def __init__(self) -> None:
        self._documents: dict[str, ReadDocument] = {}
        self._pinned: list[str] = []

    def keep(self, url: str, read: ReadDocument) -> None:
        """Add ``read`` at ``url`` and let the oldest document a page needs no more go once the run holds
        :data:`KEPT_DOCUMENTS`: a pinned one goes only when every document held is pinned."""
        self._documents.pop(url, None)
        self._documents[url] = read
        while len(self._documents) > KEPT_DOCUMENTS:
            pinned: frozenset[str] = frozenset(self._pinned)
            # The page just read is what a call came back for: it is never the one let go, and the oldest pin goes
            # when every page held besides it is pinned.
            victim: str | None = next((key for key in self._documents if key != url and key not in pinned), None)
            if victim is None:
                victim = self._pinned.pop(0)
            del self._documents[victim]

    def pin(self, url: str) -> ReadDocument | None:
        """Keep the document the run read at ``url`` — the address it asked for, or the one a redirect ended at — from
        being let go when it reads more pages, and answer it; ``None`` when it did not read it. At most
        :data:`KEPT_DOCUMENTS` are pinned at once, and the oldest pin goes when another is pinned over them."""
        read: ReadDocument | None = self.read_at(url)
        if read is None:
            return None
        key: str = (
            url
            if url in self._documents
            else next((asked for asked, held in self._documents.items() if held.document.url == url), url)
        )
        if key in self._pinned:
            self._pinned.remove(key)
        self._pinned.append(key)
        while len(self._pinned) > KEPT_DOCUMENTS:
            self._pinned.pop(0)
        return read

    def held(self, url: str) -> ReadDocument | None:
        return self._documents.get(url)

    def read_at(self, url: str) -> ReadDocument | None:
        """The document the run read at ``url``: asked for by it, or ended at it after a redirect (item 2215)."""
        held: ReadDocument | None = self._documents.get(url)
        if held is not None:
            return held
        return next((read for read in self._documents.values() if read.document.url == url), None)

    def __len__(self) -> int:
        return len(self._documents)
