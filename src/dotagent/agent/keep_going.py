"""The words of a goal that ask its run to keep going until it is done (item 132), in English or in Turkish, written
with the Turkish letters or without them. A person's task or research run whose goal holds them runs in goal mode, and
the goal checker is told so: the run goes on as long as its owner asked, on every model, not as long as its model sees
fit. A condition the run is not to come back without ("bulmadan gelme", "until you find it", item 2200) asks the same:
its goal check sends a finish that does not meet it back to work until the run's own limit, not after
``[agent] goal_patience`` rounds."""

import re

# Whole words only, the typed apostrophe or the curly one: "durmadan" (without stopping) asks, "durmak istiyorum" (I
# want to stop) and "durması" (its stopping) do not. "durma" (don't stop) asks after "hiç" or "sakın" or at the end of a
# clause, since it is also the noun of "durma noktası" (the stopping point). The lookalikes that ask nothing of the kind
# are left out: a stop with an object ("don't stop the server"), a wait ("wait until it is done", "bitene kadar bekle"),
# "durmadan önce" (before stopping), and "non-stop", which is mostly said of flights. "devam et" (go on) is left out
# too: it is how a follow-up says "continue", not "until it is done".
_KEEP_GOING: re.Pattern[str] = re.compile(
    r"\b(?:"
    r"(?:don['’]?t|do not|never) stop(?!\s+(?:the|a|an|this|that|these|those|my|your|our|their|its|any)\b)"
    r"|keep going|without stopping"
    r"|(?<!wait )(?<!waits )(?<!waiting )"
    r"until (?:it is |it['’]s |everything is |all is |they are )?(?:done|finished|complete|completed)"
    r"|(?:h[iı][çc]|sak[ıi]n) durma|durma(?=\s*(?:[.!,;:)\"'”’]|$))|durmadan(?!\s+[öo]nce)|durmay[ıi]n|durmak yok"
    r"|(?:bit(?:ene|irene|inceye)|tamamlan(?:ana|[ıi]ncaya)) kadar(?!\s+bekle)"
    # A condition the run is not to come back without (item 2200): "bulmadan gelme" (don't come back without finding
    # it), "until you find", "don't give up", "bulana kadar" (until you find it).
    r"|(?:don['’]?t|do not|never) give up"
    r"|(?:don['’]?t|do not|never) (?:come back|return)(?= (?:without|until|before|empty)\b)"
    r"|(?<!wait )(?<!waits )(?<!waiting )until you (?:find|get|have|reach|solve|crack|break|prove|succeed)"
    r"|keep (?:trying|looking|searching|digging|hunting) until"
    r"|\w+(?:madan|meden)(?:\s+\w+){0,3}?\s+(?:gelme|d[öo]nme(?!\s+dolab?)|b[ıi]rakma)"
    r"|(?:h[iı][çc]|sak[ıi]n|asla) (?:vazge[çc]me|pes etme)|vazge[çc]mek yok|pes etmek yok"
    r"|vazge[çc]me(?=\s*(?:[.!,;:)\"'”’]|$))|pes etme(?=\s*(?:[.!,;:)\"'”’]|$))"
    r"|(?:bul(?:un)?ana|[çc][öo]z(?:[üu]l)?ene|yakalayana|k[ıi]rana|ba[şs]arana|elde edene) kadar(?!\s+bekle)"
    r")\b",
    re.IGNORECASE | re.MULTILINE,
)


def keep_going_ask(goal: str) -> str | None:
    """The words of ``goal`` that ask its run to keep going until it is done, as written, or ``None`` when it asks
    nothing of the kind."""
    # Python folds the Turkish capital İ to no single lower-case letter, so it is read as i; the length stays, and the
    # words are cut from the goal as written.
    found: re.Match[str] | None = _KEEP_GOING.search(goal.replace("İ", "i"))
    return None if found is None else goal[found.start() : found.end()]
