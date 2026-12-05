"""The patterns that read a call to pay take time linear in the text and say what they said before (item 2534): a
page's ``confirm('\\n'.repeat(100000))`` reached them uncut and held the daemon for minutes (X2-01). The amounts they
read with a priced verb are found in linear time too, the same ones: a long space-grouped number made the amount
pattern read the rest of the number again at each of its groups."""

import itertools
import random
import re
import time

import pytest

from dotagent.browser.safety import dialog_is_financial
from dotagent.policy import elements, spend
from dotagent.policy.elements import asks_to_pay, label_asks_to_pay

# Each separator a page can repeat without end: blank lines, blanks around them, stops, dashes and plain spaces.
_SEPARATORS: tuple[str, ...] = ("\n", "\n ", " \n", "\r\n", "\n\t", "\n\n ", ". ", ".\n", " - ", " ", "·\n")
# The old quadratic search takes seconds on these inputs; the linear scan stays below this process-CPU bound even
# when the runner is heavily loaded. Process CPU time excludes time spent waiting to be scheduled.
_REPEATS: int = 20_000
_LIMIT_CPU_S: float = 0.5


@pytest.mark.parametrize("separator", _SEPARATORS)
@pytest.mark.parametrize("tail", ["", "Rent $1", "x"])
def test_a_long_run_of_separators_is_judged_in_linear_time(separator: str, tail: str) -> None:
    text: str = tail + separator * _REPEATS
    started: float = time.process_time()
    asks_to_pay(text)
    label_asks_to_pay(text)
    assert time.process_time() - started < _LIMIT_CPU_S, repr(separator)


# The pieces the equivalence below joins: separators of every kind and words each pattern reads.
_PIECES: tuple[str, ...] = ("\n", " ", "\t", ".", "-", "·", "pay", "order", "now", "rent", "#", "$9", "x")
_PATTERNS: tuple[re.Pattern[str], ...] = (
    elements._FINANCIAL_ACTION,
    elements._PRICED_ACTION,
    elements._BOOKING,
    elements._BOOKING_LABEL,
)


def test_the_linear_sentence_start_says_yes_to_what_the_old_one_did() -> None:
    """Every text of up to four pieces gets the same yes or no from each pattern as from its old form, whose sentence
    started after a line break with ``\\n\\s*``."""
    olds: tuple[re.Pattern[str], ...] = tuple(
        re.compile(pattern.pattern.replace(r"\n[^\S\n]*", r"\n\s*")) for pattern in _PATTERNS
    )
    assert all(old.pattern != new.pattern for old, new in zip(olds, _PATTERNS, strict=True))
    for size in range(1, 5):
        for pieces in itertools.product(_PIECES, repeat=size):
            text: str = "".join(pieces)
            for old, new in zip(olds, _PATTERNS, strict=True):
                assert (old.search(text) is None) == (new.search(text) is None), (text, new.pattern)


# Long enough that the old amount scan took about a minute (1.6 s at 3,200 groups, four times as long at each doubling).
_GROUPS: int = 20_000


@pytest.mark.parametrize("grouping", [" ", "\u00a0", "\u202f"])
@pytest.mark.parametrize("tail", ["", " 1234 €", " €", " EUR", "€"])
def test_a_long_grouped_number_in_a_dialog_is_judged_in_linear_time(grouping: str, tail: str) -> None:
    """The security review of item 2534 (finding 4): "Rent " and a number of many groups, without a currency or with
    one after it, took quadratic time in the amount scan of the dialog classifier."""
    text: str = "Rent 1" + f"{grouping}123" * _GROUPS + tail
    started: float = time.process_time()
    paid: bool = dialog_is_financial(text)
    assert time.process_time() - started < _LIMIT_CPU_S, (repr(grouping), tail)
    assert paid == (tail != ""), (repr(grouping), tail)


# The pieces of a number, the characters that group it or stand beside it, and currencies in each place they can stand.
_AMOUNT_PIECES: tuple[str, ...] = (
    "1",
    "12",
    "123",
    "1234",
    " ",
    ".",
    ",",
    "'",
    "\u2019",
    "\u00a0",
    "\u202f",
    "\t",
    "\n",
    "$",
    "€",
    "EUR",
    "eur",
    "EURO",
    "x",
    "\u0663",
    "\u2009",
)


def _matches(found: tuple[re.Match[str], ...]) -> list[tuple[tuple[int, int], dict[str, str | None]]]:
    return [(match.span(), match.groupdict()) for match in found]


def test_the_linear_amount_scan_finds_what_the_amount_pattern_found() -> None:
    """Every text of up to four pieces, and long texts of many, gets the same amounts, at the same places, with the
    same currency and spelling of its number, as ``_AMOUNT.finditer`` gave the old scan."""
    rng: random.Random = random.Random(2534)
    texts: itertools.chain[str] = itertools.chain(
        ("".join(pieces) for size in range(1, 5) for pieces in itertools.product(_AMOUNT_PIECES, repeat=size)),
        ("".join(rng.choices(_AMOUNT_PIECES, k=rng.randint(5, 40))) for _ in range(20_000)),
    )
    for text in texts:
        assert _matches(spend._amount_matches(text)) == _matches(tuple(spend._AMOUNT.finditer(text))), repr(text)
