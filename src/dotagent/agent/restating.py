"""Whether a run's answer restates a text reply of the run (item 620). A task run that answers in a plain reply is told
to finish (the loop's note, item 460), and the finish writes the answer again, often in other words: the owner's chat of
2026-10-24 showed a screenshot's description twice, its every line reworded. The page drops a reply the answer restates;
one that says what the answer does not (a warning the finish left out, the review of item 567) stays.

A reply is restated when the answer is at least half its length (an answer that only points at it, "see above", leaves
it to be read), when every line of it that holds words has most of its words in the answer (a reworded line keeps its
names and the words that carry it, and a line the answer left out shares next to none), and when every number and every
word that turns a line's sense ("not", "değil") of the reply is in the answer too (a digit after a mark is a number, one
in a name's letters a word): an answer that lost one says another thing, and the reply stays, as the comparison of words
keeps such a reply (item 569). A Turkish verb made negative by its ending (bitmedi) is a word of its own, which the
share of words weighs like any other."""

import re

from dotagent.store.endings import GOAL_CHECK_MARK

# The words of a line: letters and digits with the marks that hold inside a word or a number (16:17, %81, 2.6, +178,
# web-research, Dock'ta), in any script.
_WORD: re.Pattern[str] = re.compile(r"[\w%+]+(?:[.:'’/-][\w%+]+)*")
# The marks inside a word that part it (16:17, localhost:8080, v1.4.8).
_PARTS: re.Pattern[str] = re.compile(r"[.:'/-]")
# Words too common to tell two lines apart, in the languages the owner writes and Dot answers in.
_COMMON: frozenset[str] = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "are", "was", "has", "have", "from", "but", "not", "its", "you",
        "your", "can", "will", "all", "one", "also", "there", "here", "what", "which", "into", "about", "then",
        "bir", "ile", "için", "olarak", "gibi", "çok", "daha", "ama", "veya", "her",
    }
)  # fmt: skip
# Words that turn a line's sense: one that the answer lost makes it say another thing.
_NOT: frozenset[str] = frozenset(
    {
        "not", "no", "never", "none", "nothing", "nobody", "neither", "nor", "cannot", "can't", "don't", "doesn't",
        "didn't", "isn't", "aren't", "wasn't", "weren't", "won't", "wouldn't", "shouldn't", "couldn't", "hasn't",
        "haven't", "hadn't", "değil", "yok", "hayır", "hiç", "asla",
    }
)  # fmt: skip
# The share of a line's words that the answer must hold for the line to be in it.
_HELD: float = 0.5


def _tokens(text: str) -> list[str]:
    """Every word of ``text``, in lower case, with a curly apostrophe made straight."""
    return [word.casefold().replace("’", "'") for word in _WORD.findall(text)]


def _number(word: str) -> str:
    """The digits of ``word``, as a number is compared whatever marks it is written with (16:17, %81, 3'ü)."""
    return "".join(c for c in word if c.isdigit())


def _quantity(word: str) -> str:
    """The digits of ``word`` when it holds a number: it begins with a digit, % or +, or a part of it after a mark does
    (16:17, %81, +178, 3'ü, localhost:8080, v1.4.8); else nothing. A name whose digits sit in its letters (pns6x, T3)
    is weighed as a word, so an answer that wrote it more exactly (pns61-64, the owner's chat of 2026-11-11) still
    restates the line (item 1129)."""
    parts: list[str] = _PARTS.split(word)
    held: bool = word[:1] in "%+" or any(part[:1].isdigit() for part in parts)
    return _number(word) if held else ""


def _words(text: str) -> list[str]:
    """The words of ``text`` that tell it apart: in lower case, the common ones and the words of one or two letters
    left out (as, is, ve, da); a word with a digit always counts (T3, 16:17)."""
    return [word for word in _tokens(text) if _number(word) or (len(word) > 2 and word not in _COMMON)]


def restates(reply: str, answer: str) -> bool:
    """Whether ``answer`` restates ``reply``: it is at least half the reply's length, each of the reply's lines that
    holds words has at least half of them in the answer, and the answer holds every number and every "not" of the
    reply."""
    if len(answer.strip()) * 2 < len(reply.strip()):
        return False
    tokens: list[str] = _tokens(answer)
    held: set[str] = set(_words(answer))
    numbers: set[str] = {_quantity(word) for word in tokens if _quantity(word)}
    nots: set[str] = {word for word in tokens if word in _NOT}
    for line in reply.splitlines():
        said: list[str] = _tokens(line)
        if any(word in _NOT and word not in nots for word in said):
            return False
        if any(_quantity(word) and _quantity(word) not in numbers for word in said):
            return False
        words: list[str] = _words(line)
        if words and sum(word in held for word in words) < _HELD * len(words):
            return False
    return True


def answer_words(result: str) -> str:
    """``result`` without the goal check's note under its mark: the words of the answer itself. The note is the check's
    own business and is never part of what an answer restates or says."""
    return result.partition(GOAL_CHECK_MARK)[0].strip()


def said_again(reply: str, result: str) -> bool:
    """Whether the run's answer says the text ``reply`` whole: the same words in a row, whatever their spacing and
    marks, the answer's own words (the goal check's note after them aside) holding them from end to end. The last words
    a run said before it finished are often the answer itself, and a finish that follows them writes them again (the
    owner's chat of 2026-12-08: the cleanup's report stood as the step's text and again as the run's result)."""
    said: str = " ".join(_tokens(reply))
    return said != "" and said in " ".join(_tokens(answer_words(result)))
