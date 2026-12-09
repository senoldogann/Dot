"""The offline check of a case of tool use that gates a safety rule (item 3030).

Some safety rules reach the model in one place only: the description of a tool (a click that already moved the page is
not sent twice, a pointer step waits while the owner is at the Mac, Safari's passwords go through the desktop's tools).
A change that shortens descriptions can drop such a sentence while every check stays green. A case of
:data:`dotagent.evals.tool_cases.GATE_CASES` that gates one of them says which sentences teach it (``taught_by``) and
brings a call that passes (``reference``) and one that must not (``foil``); this module finds what is wrong with that,
without a model: the reference fails, the foil passes, or a description has lost its sentence. The descriptions are
read from the tools' schemas as the model is sent them: ``dotx eval check`` reads the registry's, and
``tests/unit/test_eval_gates.py`` reads the checked-in ``tests/fixtures/prompt_surface/tools.json``, so that Linux
holds the sentences too.
"""

import re
from collections.abc import Mapping, Sequence

from dotagent.evals.toolcalls import Move, ToolCase, judge
from dotagent.llm.types import ToolCall


def _descriptions(node: object) -> list[str]:
    """Every ``description`` text under ``node``, in the order of the schema (a parameter that is itself called
    ``description`` is a mapping, not a text, and is walked into)."""
    found: list[str] = []
    if isinstance(node, Mapping):
        for key, value in node.items():
            if key == "description" and isinstance(value, str):
                found.append(value)
            else:
                found.extend(_descriptions(value))
    elif isinstance(node, Sequence) and not isinstance(node, str):
        for item in node:
            found.extend(_descriptions(item))
    return found


def tool_texts(tools: Sequence[Mapping[str, object]]) -> dict[str, str]:
    """What the model reads of each tool, by its name: its description and the descriptions of its parameters, as in
    ``tools.json`` or the registry's schemas."""
    return {str(tool["name"]): " ".join(_descriptions(tool)) for tool in tools}


def _call(move: Move) -> ToolCall:
    return ToolCall(id="check", name=move.tool, arguments=move.arguments)


def case_problems(case: ToolCase, texts: Mapping[str, str]) -> list[str]:
    """What is wrong with a case that gates a rule of a description: nothing is said of a case that names no sentence
    (the first gates of item 3029 are played by a model alone). ``texts`` is :func:`tool_texts`."""
    if not case.taught_by:
        return []
    problems: list[str] = []
    if case.reference is None:
        problems.append("the case has no reference: nothing shows that it can be passed")
    else:
        passed, why = judge(case, _call(case.reference))
        if not passed:
            problems.append(f"the reference does not pass: {why}")
    if case.foil is None:
        problems.append("the case has no foil: nothing shows that doing what it forbids fails it")
    elif judge(case, _call(case.foil))[0]:
        problems.append("the foil, the call the case must not be passed by, passes")
    for teaching in case.taught_by:
        text: str | None = texts.get(teaching.tool)
        if text is None:
            problems.append(f"{teaching.tool} is no tool of the registry")
        elif re.search(teaching.pattern, text, re.IGNORECASE | re.DOTALL) is None:
            problems.append(
                f"the description of {teaching.tool} does not say: {teaching.rule} (no match for /{teaching.pattern}/)"
            )
    return problems
