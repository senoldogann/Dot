"""The documents a run's ``web_fetch`` read (item 956): the eight a run keeps, and the page a call must go back to,
which is pinned so that reading on does not push it out (item 2396)."""

from dotagent.web.documents import KEPT_DOCUMENTS, ReadableText, ReadDocument, ReadDocuments
from dotagent.web.types import FetchedDocument


def _read(url: str, text: str = "a page") -> ReadDocument:
    document = FetchedDocument(
        url=url, status=200, media_type="text/html", charset="utf-8", body=b"", truncated=False, redirected_from=()
    )
    return ReadDocument(
        document=document, readable=ReadableText(title="", description="", text=text), cut_at=None, lead="", tail=""
    )


def test_a_pinned_page_is_held_after_the_pages_read_behind_it() -> None:
    documents = ReadDocuments()
    documents.keep("https://hackerone.com/acme/policy_scopes", _read("https://hackerone.com/acme/policy_scopes"))
    pinned = documents.pin("https://hackerone.com/acme/policy_scopes")
    assert pinned is not None
    for index in range(KEPT_DOCUMENTS + 3):
        documents.keep(f"https://acme.com/{index}", _read(f"https://acme.com/{index}"))
    assert documents.read_at("https://hackerone.com/acme/policy_scopes") is pinned
    assert len(documents) == KEPT_DOCUMENTS


def test_the_oldest_document_nothing_pinned_is_the_one_let_go() -> None:
    documents = ReadDocuments()
    for index in range(KEPT_DOCUMENTS):
        documents.keep(f"https://acme.com/{index}", _read(f"https://acme.com/{index}"))
    documents.pin("https://acme.com/0")
    documents.keep("https://acme.com/new", _read("https://acme.com/new"))
    assert documents.read_at("https://acme.com/0") is not None
    assert documents.read_at("https://acme.com/1") is None
    assert documents.read_at("https://acme.com/new") is not None


def test_a_page_pinned_by_the_address_a_redirect_ended_at_is_the_one_held() -> None:
    documents = ReadDocuments()
    documents.keep("https://acme.com/scope", _read("https://acme.com/security"))
    assert documents.pin("https://acme.com/security") is not None
    for index in range(KEPT_DOCUMENTS + 2):
        documents.keep(f"https://acme.com/{index}", _read(f"https://acme.com/{index}"))
    assert documents.read_at("https://acme.com/security") is not None


def test_a_page_the_run_did_not_read_is_not_pinned() -> None:
    documents = ReadDocuments()
    documents.keep("https://acme.com/scope", _read("https://acme.com/scope"))
    assert documents.pin("https://acme.com/another") is None
    assert len(documents) == 1


def test_the_oldest_pin_goes_when_a_run_holds_only_pinned_pages() -> None:
    documents = ReadDocuments()
    urls: list[str] = [f"https://acme.com/{index}" for index in range(KEPT_DOCUMENTS)]
    for url in urls:
        documents.keep(url, _read(url))
        documents.pin(url)
    documents.keep("https://acme.com/next", _read("https://acme.com/next"))
    assert documents.read_at(urls[0]) is None
    assert documents.read_at(urls[1]) is not None
    assert len(documents) == KEPT_DOCUMENTS


def test_a_pin_lives_in_the_run_memory_and_is_not_carried_to_the_next_run() -> None:
    """The pin is the run's own: a second run's documents hold nothing it did not read."""
    first = ReadDocuments()
    first.keep("https://acme.com/scope", _read("https://acme.com/scope"))
    assert first.pin("https://acme.com/scope") is not None
    assert ReadDocuments().read_at("https://acme.com/scope") is None
