"""The models Dot stores as JSON keep the values they accepted (item 2698).

``dotagent.store.stored_schemas`` names every pydantic model whose JSON Dot writes and reads back, and renders each
one's JSON schema into ``tests/fixtures/stored_schemas/``: a change to a stored shape fails here until
``uv run python scripts/stored_schemas.py`` writes the files again in the same pull request, so the review reads it as a
diff. What the failure says besides "stale" is what matters: a change that removes a value the schema accepted (a
``Literal`` member, an enum value, a field, a union branch, a type, or that adds a constraint or a required field with
no default) is not one to write down and go on with, since a stored row or file written by an older Dot holds that
value and will fail to load - as the owner's team review did after item 2653 removed ``routines`` from ``OverloadKind``
(PR #1841, ``GONE_REASON_KINDS``). The model must accept the old value on read or the stored data must be migrated, and
only then is the snapshot written again.
"""

import difflib
import json
from pathlib import Path

import pytest

from dotagent.core.types import JsonObject
from dotagent.store.stored_schemas import (
    SNAPSHOT_DIR,
    STORED,
    removed_values,
    render_stored_schemas,
    stale_files,
)

_FOLDER: Path = Path(__file__).resolve().parent.parent.parent / SNAPSHOT_DIR
_SHOWN_LINES: int = 120
_REMOVAL: str = (
    "A model Dot stores as JSON no longer accepts a value that data written by an older Dot holds, so a stored row or "
    "file would fail to load. Accept the old value on read (as GONE_REASON_KINDS does for the team review, PR #1841) "
    "or migrate the stored data, then run `uv run python scripts/stored_schemas.py` and commit "
    f"{SNAPSHOT_DIR} with the change; writing the snapshot again without either hides the break."
)
_CHANGE: str = (
    "The JSON schema of a model Dot stores changed without removing a value an older Dot wrote (an accepted value, a "
    "field or a description was added or changed). Run `uv run python scripts/stored_schemas.py`, read the diff, and "
    f"commit {SNAPSHOT_DIR} with the change; a field an older stored document lacks must have a default."
)


def _shown(stale: list[str], rendered: dict[str, str]) -> list[str]:
    """The start of the diff of each stale snapshot, checked-in against rendered."""
    lines: list[str] = []
    for name in stale:
        kept: Path = _FOLDER / name
        before: list[str] = kept.read_text(encoding="utf-8").splitlines() if kept.exists() else []
        after: list[str] = rendered.get(name, "").splitlines()
        lines.extend(difflib.unified_diff(before, after, f"checked in/{name}", f"rendered/{name}", lineterm="", n=1))
    return lines[:_SHOWN_LINES]


def test_every_model_dot_stores_as_json_keeps_the_values_it_accepted() -> None:
    rendered: dict[str, str] = render_stored_schemas()
    stale: list[str] = stale_files(_FOLDER, rendered)
    if not stale:
        return
    broken: list[str] = []
    for stored in STORED:
        name: str = f"{stored.name}.json"
        kept: Path = _FOLDER / name
        if name not in rendered or not kept.exists():
            continue
        before: JsonObject = json.loads(kept.read_text(encoding="utf-8"))
        after: JsonObject = json.loads(rendered[name])
        broken.extend(
            f"  {stored.model} ({stored.where}): {lost}" for lost in removed_values(before, after, stored.model)
        )
    shown: list[str] = _shown(stale, rendered)
    if broken:
        pytest.fail(
            f"{_REMOVAL}\n\nWhat was removed:\n"
            + "\n".join(broken)
            + f"\n\nStale: {', '.join(stale)}\n"
            + "\n".join(shown)
        )
    pytest.fail(f"{_CHANGE}\n\nStale: {', '.join(stale)}\n" + "\n".join(shown))


def test_each_stored_model_has_its_own_snapshot() -> None:
    names: list[str] = [stored.name for stored in STORED]
    assert len(names) == len(set(names)), f"two stored models share a snapshot name: {names}"
    assert len(render_stored_schemas()) == len(STORED)


def test_a_removed_literal_member_names_the_model_and_the_value() -> None:
    before: JsonObject = {
        "title": "TeamReviewState",
        "type": "object",
        "properties": {"every": {"enum": ["off", "daily", "weekly"]}},
        "required": ["every"],
    }
    after: JsonObject = {
        "title": "TeamReviewState",
        "type": "object",
        "properties": {"every": {"enum": ["off", "daily"]}},
        "required": ["every"],
    }
    assert removed_values(before, after, "TeamReviewState") == [
        "TeamReviewState.every no longer accepts the value 'weekly'"
    ]


def test_a_literal_that_shrank_to_one_member_is_read_as_a_const() -> None:
    """Pydantic writes a one-member ``Literal`` as ``const``, so a two-to-one removal is no enum against enum."""
    before: JsonObject = {
        "type": "object",
        "properties": {"kind": {"enum": ["orders", "done_share"], "type": "string"}},
    }
    after: JsonObject = {"type": "object", "properties": {"kind": {"const": "done_share", "type": "string"}}}
    assert removed_values(before, after, "OverloadReason") == [
        "OverloadReason.kind no longer accepts the value 'orders'"
    ]


def test_an_added_literal_member_is_no_removal() -> None:
    before: JsonObject = {"type": "object", "properties": {"every": {"enum": ["off", "daily"]}}}
    after: JsonObject = {"type": "object", "properties": {"every": {"enum": ["off", "daily", "weekly"]}}}
    assert removed_values(before, after, "TeamReviewState") == []


def test_a_removed_field_is_named() -> None:
    before: JsonObject = {
        "type": "object",
        "properties": {"every": {"type": "string"}, "error": {"type": "string"}},
    }
    after: JsonObject = {"type": "object", "properties": {"every": {"type": "string"}}}
    assert removed_values(before, after, "TeamReviewState") == ["TeamReviewState no longer has the field 'error'"]


def test_a_removed_union_branch_is_named() -> None:
    before: JsonObject = {
        "type": "object",
        "properties": {"review": {"anyOf": [{"$ref": "#/$defs/TeamReview"}, {"type": "null"}]}},
    }
    after: JsonObject = {"type": "object", "properties": {"review": {"$ref": "#/$defs/TeamReview"}}}
    assert removed_values(before, after, "TeamReviewState") == ["TeamReviewState.review no longer accepts null"]


def test_a_new_required_field_with_no_default_is_named() -> None:
    before: JsonObject = {"type": "object", "properties": {"every": {"type": "string"}}, "required": ["every"]}
    after: JsonObject = {
        "type": "object",
        "properties": {"every": {"type": "string"}, "manager": {"type": "string"}},
        "required": ["every", "manager"],
    }
    assert removed_values(before, after, "TeamReviewState") == [
        "TeamReviewState has a new required field 'manager', which a stored document written before it lacks"
    ]


def test_a_new_optional_field_is_no_removal() -> None:
    before: JsonObject = {"type": "object", "properties": {"every": {"type": "string"}}, "required": ["every"]}
    after: JsonObject = {
        "type": "object",
        "properties": {"every": {"type": "string"}, "manager": {"type": "string", "default": "dot"}},
        "required": ["every"],
    }
    assert removed_values(before, after, "TeamReviewState") == []


def test_a_tightened_constraint_is_named() -> None:
    before: JsonObject = {"type": "object", "properties": {"why": {"type": "string", "maxLength": 100}}}
    after: JsonObject = {"type": "object", "properties": {"why": {"type": "string", "maxLength": 40}}}
    assert removed_values(before, after, "TeamReviewState") == [
        "TeamReviewState.why is narrower: maxLength fell from 100 to 40"
    ]
