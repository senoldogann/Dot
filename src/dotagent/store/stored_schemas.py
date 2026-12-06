"""The models Dot stores as JSON, and the schema of each as a file that is checked in (item 2698).

On 2026-12-06 item 2653 removed ``routines`` from the ``Literal`` of ``OverloadKind``
(:mod:`dotagent.agent.team_load`), a model the team review keeps in the store's ``kv`` table and reads back with
``TeamReviewState.model_validate_json``: the owner's stored review then failed to load on every tick, until the review
accepted the old value again (PR #1841, ``GONE_REASON_KINDS``). A ``Literal`` is a promise to every row written before
it as much as to the code that writes it now, so the promise is checked here: :data:`STORED` names every pydantic model
whose JSON Dot writes and reads back, :func:`render_stored_schemas` renders each one's JSON schema, and
``tests/unit/test_stored_schemas.py`` compares it with ``tests/fixtures/stored_schemas/``. A change that removes an
accepted value (a ``Literal`` member, an enum value, a field, a union branch, a type, or that adds a constraint or a
required field with no default) fails with the model, where it is kept and the value that was lost, and says to accept
the old value on read or migrate the data before the snapshot is written again.

The files are written by ``uv run python scripts/stored_schemas.py``, as the prompt surface is by
``scripts/prompt_surface.py`` (item 1858): a change to a stored shape is committed with its snapshot, so the review
reads it as a diff, and an added value is safe once the snapshot is written again.

What is in the list: a model whose ``model_dump_json`` (or ``TypeAdapter.dump_json``) output Dot writes somewhere it
reads back with ``model_validate_json`` (or ``TypeAdapter.validate_json``) - a key of the store's ``kv`` table, a JSON
column of one of its tables, or a file in Dot's home. What is not: a model of a provider's answer, a page or an agent's
own file (read but never written by Dot), and a record whose columns are SQLite's, not JSON.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from pydantic import BaseModel, TypeAdapter

from dotagent.agent.context_parts import ContextParts
from dotagent.agent.team_review import TeamReviewState
from dotagent.browser.extensions import ExtensionRecord
from dotagent.browser.site_action_store import AuditLine
from dotagent.browser.site_actions import SiteAction
from dotagent.channels.handles import ImessageState
from dotagent.channels.imessage import SentLog, SentPictures
from dotagent.channels.seen import SeenCommand
from dotagent.core.types import JsonObject
from dotagent.evals.results import EvalReport
from dotagent.help.added import AddedServers
from dotagent.help.elsewhere import SkillCopy
from dotagent.hooks.model import HookFile
from dotagent.llm.pricing import PriceBook
from dotagent.mcp.connected import ConnectedServers
from dotagent.mcp.signin import StoredSignIn
from dotagent.memory.service import OwnerSection
from dotagent.oauth.accounts import PendingRevoke
from dotagent.oauth.tokens import Account, Tokens
from dotagent.payments.keys import KeysFile
from dotagent.plugins.scout_types import ScoutState
from dotagent.process_groups import GroupRecord
from dotagent.repair.claude import WorkerChoice
from dotagent.repair.night import FastSeen, KeptWindow, LiveSession, SessionLog, _OpeningPull
from dotagent.repair.problems import Book
from dotagent.restart_flag import RestartFlag
from dotagent.scheduler.failures import FiringFailures
from dotagent.scheduler.idle import IdleState
from dotagent.scheduler.recovery import ScheduleRetries
from dotagent.scheduler.watch import WatchState
from dotagent.server.phone_metrics import _Kept
from dotagent.store.daily import DailyMetric
from dotagent.store.models import (
    AgentLook,
    ChatChoices,
    DraftMailbox,
    FollowUpOf,
    LessonSave,
    MemoryRecord,
    MergedSource,
    ModeAudit,
    ObjectiveNote,
    ObjectiveWorkflow,
    OwnerWord,
    RunMade,
    RunPicks,
    ScheduleCommand,
)
from dotagent.undo.journal import JournalEntry
from dotagent.updates.state import UpdatesState
from dotagent.watchdog import WatchdogState

# The folder of the checked-in files, from the repository's root.
SNAPSHOT_DIR: Path = Path("tests") / "fixtures" / "stored_schemas"


@dataclass(frozen=True, slots=True)
class Stored:
    """One stored document: its snapshot's name, the model the failure names, where Dot keeps it, and the model class
    (or :class:`~pydantic.TypeAdapter` of the list or tuple around one)."""

    name: str
    model: str
    where: str
    shape: type[BaseModel] | TypeAdapter[Any]

    def schema(self) -> JsonObject:
        """The JSON schema of the model, as pydantic renders it."""
        if isinstance(self.shape, TypeAdapter):
            return cast(JsonObject, self.shape.json_schema())
        return self.shape.model_json_schema()


# The models, grouped by where Dot keeps them. A model added to a place below joins this list in the commit that adds
# it: an unlisted model is a shape no snapshot protects.
STORED: tuple[Stored, ...] = (
    # The store's JSON columns, read back with model_validate_json or a TypeAdapter.
    Stored("agent_look", "AgentLook", "the `look:dot` key of the store's kv table", AgentLook),
    Stored("chat_choices", "ChatChoices", "the `choices` column of `threads`", ChatChoices),
    Stored("draft_mailbox", "DraftMailbox", "the `mailbox` column of `drafts`", DraftMailbox),
    Stored("follow_up_of", "FollowUpOf", "the `follow_up` column of `queued_messages`", FollowUpOf),
    Stored(
        "merged_source", "MergedSource", "the `merged_from` column of `memories`", TypeAdapter(tuple[MergedSource, ...])
    ),
    Stored("memory_record", "MemoryRecord", "the `note` column of `memory_trash`", MemoryRecord),
    Stored("mode_audit", "ModeAudit", "the `mode_audit` column of `runs` and a queued message's audit key", ModeAudit),
    Stored(
        "objective_note", "ObjectiveNote", "the `notes` column of `objectives`", TypeAdapter(tuple[ObjectiveNote, ...])
    ),
    Stored("objective_workflow", "ObjectiveWorkflow", "the `workflow` column of `objectives`", ObjectiveWorkflow),
    Stored("owner_word", "OwnerWord", "the `owner_words` column of `runs`", TypeAdapter(tuple[OwnerWord, ...])),
    Stored("run_made", "RunMade", "the `made_by_run` column of `schedules`", RunMade),
    Stored("run_picks", "RunPicks", "the `picks` column of `queued_messages`", RunPicks),
    Stored("schedule_command", "ScheduleCommand", "the `command` column of `schedules`", ScheduleCommand),
    Stored(
        "context_parts",
        "ContextParts",
        "the data of a run's `context_parts` event",
        ContextParts,
    ),
    Stored(
        "lesson_save", "LessonSave", "the `lessons.saved` key of the store's kv table", TypeAdapter(list[LessonSave])
    ),
    # The store's kv table, read back by the daemon.
    Stored("team_review_state", "TeamReviewState", "the `team_review` key of the store's kv table", TeamReviewState),
    Stored("watch_state", "WatchState", "the `scheduler.watch.<id>` keys of the store's kv table", WatchState),
    Stored("idle_state", "IdleState", "the `scheduler.idle.<id>` keys of the store's kv table", IdleState),
    Stored(
        "schedule_retries", "ScheduleRetries", "the `schedule_retries` key of the store's kv table", ScheduleRetries
    ),
    Stored("firing_failures", "FiringFailures", "the `schedule_failures` key of the store's kv table", FiringFailures),
    Stored("imessage_state", "ImessageState", "the `channels.imessage` key of the store's kv table", ImessageState),
    Stored("seen_command", "SeenCommand", "the `channels.imessage.command` key of the store's kv table", SeenCommand),
    Stored("sent_log", "SentLog", "the `imessage.sent` key of the store's kv table", SentLog),
    Stored("sent_pictures", "SentPictures", "the `imessage.pictures` key of the store's kv table", SentPictures),
    Stored("owner_section", "OwnerSection", "the `owner.section` key of the store's kv table", OwnerSection),
    Stored("restart_flag", "RestartFlag", "the `service.restart_pending` key of the store's kv table", RestartFlag),
    Stored("repair_book", "Book", "the `repair.book` key of the store's kv table", Book),
    Stored("repair_session_log", "SessionLog", "the `repair.sessions` key of the store's kv table", SessionLog),
    Stored("repair_live_session", "LiveSession", "the `repair.live` key of the store's kv table", LiveSession),
    Stored("repair_fast_seen", "FastSeen", "the `repair.fast_mode` key of the store's kv table", FastSeen),
    Stored("repair_worker_choice", "WorkerChoice", "the `repair.worker` key of the store's kv table", WorkerChoice),
    Stored(
        "repair_kept_window",
        "KeptWindow",
        "the `repair.limit` key of the store's kv table",
        KeptWindow,
    ),
    Stored(
        "repair_opening_pull",
        "OpeningPull",
        "the `repair.opening_pr` key of the store's kv table (`_OpeningPull`)",
        _OpeningPull,
    ),
    Stored("scout_state", "ScoutState", "the `plugins.scout` key of the store's kv table", ScoutState),
    Stored(
        "phone_metrics", "PhoneReports", "the `phone.metrics.<phone id>` key of the store's kv table (`_Kept`)", _Kept
    ),
    Stored(
        "oauth_accounts",
        "Account",
        "the `oauth.accounts` key of the store's kv table",
        TypeAdapter(list[Account]),
    ),
    Stored(
        "oauth_pending_revokes",
        "PendingRevoke",
        "the `oauth.pending_revokes` key of the store's kv table",
        TypeAdapter(list[PendingRevoke]),
    ),
    Stored("oauth_tokens", "Tokens", "the login Keychain's item of a signed-in account", Tokens),
    # The files Dot writes in its home and reads back.
    Stored("added_servers", "AddedServers", "the `added-servers.json` file in Dot's home", AddedServers),
    Stored(
        "skill_copy",
        "SkillCopy",
        "the `.added-elsewhere.json` marker of a skill copied from another agent",
        SkillCopy,
    ),
    Stored("payment_keys", "KeysFile", "the `payment_keys.json` file in Dot's home", KeysFile),
    Stored("hooks_file", "HookFile", "the `hooks.json` file in Dot's home", HookFile),
    Stored("connected_servers", "ConnectedServers", "the connected-servers record in Dot's home", ConnectedServers),
    Stored("stored_sign_in", "StoredSignIn", "the MCP sign-in files under Dot's home", StoredSignIn),
    Stored("updates_state", "UpdatesState", "the `updates/state.json` file in Dot's home", UpdatesState),
    Stored("watchdog_state", "WatchdogState", "the `watchdog.json` file in Dot's home", WatchdogState),
    Stored("process_group", "GroupRecord", "a process group's record under Dot's home", GroupRecord),
    Stored("site_action", "SiteAction", "a version file under `<home>/site-actions/`", SiteAction),
    Stored("site_action_audit_line", "AuditLine", "the `audit.jsonl` beside a site action", AuditLine),
    Stored("browser_extensions", "ExtensionRecord", "the Chrome profile's `dot-extensions.json`", ExtensionRecord),
    Stored("undo_journal_entry", "JournalEntry", "the undo journal (`journal.jsonl`) of a run", JournalEntry),
    Stored("daily_metric", "DailyMetric", "the daily metrics file (`metrics.jsonl`)", DailyMetric),
    Stored("price_book", "PriceBook", "the `prices.json` file in Dot's home", PriceBook),
    Stored("eval_report", "EvalReport", "an eval report's JSON file", EvalReport),
)


def render_stored_schemas() -> dict[str, str]:
    """The snapshot files by name: each model's JSON schema, sorted and indented, so that the same code renders the
    same file anywhere."""
    return {
        f"{stored.name}.json": json.dumps(stored.schema(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        for stored in STORED
    }


def stale_files(folder: Path, rendered: dict[str, str]) -> list[str]:
    """The names of ``rendered`` that ``folder`` lacks or holds otherwise, and of the files it holds that are not
    rendered any more."""
    kept: set[str] = {path.name for path in folder.iterdir()} if folder.is_dir() else set()
    differing: list[str] = [
        name
        for name, text in rendered.items()
        if name not in kept or (folder / name).read_text(encoding="utf-8") != text
    ]
    return sorted([*differing, *(kept - set(rendered))])


def write_schemas(folder: Path, rendered: dict[str, str]) -> None:
    """Write ``rendered`` into ``folder``, removing the files it holds that are not rendered any more."""
    folder.mkdir(parents=True, exist_ok=True)
    for path in folder.iterdir():
        if path.name not in rendered:
            path.unlink()
    for name, text in rendered.items():
        (folder / name).write_text(text, encoding="utf-8")


# The keywords pydantic writes for a constraint, by the direction of a change that narrows what a value may be.
_NARROWING_MAX: tuple[str, ...] = ("maxLength", "maxItems", "maxProperties", "maximum", "exclusiveMaximum")
_NARROWING_MIN: tuple[str, ...] = ("minLength", "minItems", "minProperties", "minimum", "exclusiveMinimum")
_NARROWING_OTHER: tuple[str, ...] = ("pattern", "multipleOf", "uniqueItems")


def _value(value: object) -> str:
    """A value as a failure message writes it: a string quoted the Python way, anything else as JSON."""
    return repr(value) if isinstance(value, str) else json.dumps(value, sort_keys=True)


def _branch(branch: object) -> str:
    """What a branch of a union accepts, in a few words."""
    if isinstance(branch, dict):
        if "$ref" in branch:
            return str(branch["$ref"]).rsplit("/", 1)[-1]
        if "const" in branch:
            return _value(branch["const"])
        if "type" in branch and not isinstance(branch["type"], list):
            return str(branch["type"])
        if "enum" in branch and isinstance(branch["enum"], list):
            return "one of " + ", ".join(_value(member) for member in branch["enum"])
    return json.dumps(branch, sort_keys=True)


def _accepted_values(schema: dict[str, Any]) -> list[object] | None:
    """The values a ``Literal`` or an enum accepts, as pydantic writes them: an ``enum`` list, or a one-member
    ``Literal`` as a ``const``. ``None`` for a schema that does not name them."""
    values: object = schema.get("enum")
    if isinstance(values, list):
        return list(values)
    return [schema["const"]] if "const" in schema else None


def _type_names(value: object) -> set[str]:
    """The names a schema's ``type`` accepts, one or in a list."""
    if isinstance(value, str):
        return {value}
    return {str(one) for one in value} if isinstance(value, list) else set()


def _signature(schema: object) -> str:
    """A branch's acceptance alone, without the title or description pydantic may add beside it."""
    if not isinstance(schema, dict):
        return json.dumps(schema, sort_keys=True)
    for key in ("$ref", "const"):
        if key in schema:
            return f"{key}:{json.dumps(schema[key], sort_keys=True)}"
    if "type" in schema and not isinstance(schema["type"], list):
        return f"type:{schema['type']}"
    if "enum" in schema and isinstance(schema["enum"], list):
        return "enum:" + json.dumps(schema["enum"], sort_keys=True)
    return json.dumps(schema, sort_keys=True)


def removed_values(before: JsonObject, after: JsonObject, model: str) -> list[str]:
    """What ``after`` no longer accepts that ``before`` did, each as a line naming the model and the value: a
    ``Literal`` member or enum value, a field, a union branch, a type, a ``const``, a new constraint, or a new required
    field that a stored document written before it lacks. Empty when the change only adds or widens."""
    found: list[str] = []
    _compare(before, after, model, found)
    return found


def _compare(before: object, after: object, where: str, found: list[str]) -> None:
    """Walk two JSON schemas side by side, adding what ``after`` no longer accepts to ``found``."""
    if not isinstance(before, dict) or not isinstance(after, dict):
        return
    old_values: list[object] | None = _accepted_values(before)
    new_values: list[object] | None = _accepted_values(after)
    if old_values is not None and new_values is not None:
        found.extend(
            f"{where} no longer accepts the value {_value(member)}" for member in old_values if member not in new_values
        )
    for keyword in ("anyOf", "oneOf"):
        old_branches: object = before.get(keyword)
        if not isinstance(old_branches, list):
            continue
        new_branches: object = after.get(keyword)
        kept: set[str] = (
            {_signature(branch) for branch in new_branches} if isinstance(new_branches, list) else {_signature(after)}
        )
        found.extend(
            f"{where} no longer accepts {_branch(branch)}" for branch in old_branches if _signature(branch) not in kept
        )
    old_types: set[str] = _type_names(before.get("type"))
    new_types: set[str] = _type_names(after.get("type"))
    if old_types and new_types:
        found.extend(f"{where} no longer accepts the type {one}" for one in sorted(old_types - new_types))
    found.extend(_narrower(before, after, where))
    old_properties: object = before.get("properties")
    new_properties: object = after.get("properties")
    if isinstance(old_properties, dict) and isinstance(new_properties, dict):
        found.extend(
            f"{where} no longer has the field {name!r}" for name in old_properties if name not in new_properties
        )
        for name, schema in old_properties.items():
            if name in new_properties:
                _compare(schema, new_properties[name], f"{where}.{name}", found)
        old_required: object = before.get("required")
        new_required: object = after.get("required")
        if isinstance(new_required, list):
            was: set[str] = {str(name) for name in old_required} if isinstance(old_required, list) else set()
            for name in new_required:
                if str(name) in was:
                    continue
                field: object = new_properties.get(str(name))
                if isinstance(field, dict) and "default" in field:
                    continue
                found.append(
                    f"{where} has a new required field {name!r}, which a stored document written before it lacks"
                )
    for key in ("items", "additionalProperties"):
        if key in before and key in after:
            _compare(before[key], after[key], where, found)
    for key in ("$defs", "definitions"):
        old_defs: object = before.get(key)
        new_defs: object = after.get(key)
        if isinstance(old_defs, dict) and isinstance(new_defs, dict):
            for name, schema in old_defs.items():
                if name in new_defs:
                    _compare(schema, new_defs[name], str(name), found)


def _narrower(before: dict[str, Any], after: dict[str, Any], where: str) -> list[str]:
    """The constraints ``after`` adds or tightens, which a value accepted before may now fail."""
    found: list[str] = []
    for key in (*_NARROWING_MAX, *_NARROWING_MIN):
        old: object = before.get(key)
        new: object = after.get(key)
        if not isinstance(new, int | float):
            continue
        if not isinstance(old, int | float):
            found.append(f"{where} is narrower: a new {key} of {new}")
        elif (key in _NARROWING_MAX and new < old) or (key in _NARROWING_MIN and new > old):
            found.append(f"{where} is narrower: {key} fell from {old} to {new}")
    for key in _NARROWING_OTHER:
        old = before.get(key)
        new = after.get(key)
        if new is not None and old != new:
            found.append(f"{where} is narrower: {'a new' if old is None else 'a changed'} {key} of {_value(new)}")
    return found
