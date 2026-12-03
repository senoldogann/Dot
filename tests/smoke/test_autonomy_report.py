"""Item 2425: ``dotx autonomy report`` reads what the runs really did from the store. A chat run in the real loop edits
a file and ``dotx undo --apply`` takes it back, which is recorded as a revert; runs of a schedule, Dot's own
initiative, a run one of them delegated to and an eval run stand beside it, and a session of the repair night that
left its fix for the owner. The report
counts each task by its source, its verified finish (a proof check that passed), the questions put to the owner
(the delegated run's counted for its task, yolo's answers not) and the revert, and says that the revert rate rose
from the week before.

No network and no model service is used: the scripted model plays the chat run.
"""

import asyncio
import sqlite3
import time
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

import pytest
import pytest_asyncio

from dotagent import cli_undo
from dotagent.agent.manager import RunManager
from dotagent.autonomy import REVERTED_EVENT
from dotagent.cli_autonomy import cmd_autonomy_report
from dotagent.cli_commands import AutonomyReportCommand
from dotagent.cli_undo import UndoCommand, cmd_undo
from dotagent.config import load_default_config
from dotagent.core.errors import UndoError
from dotagent.core.paths import db_path
from dotagent.evals import EVAL_SOURCE
from dotagent.evals.runner import SCRIPTED_MODEL, eval_config, eval_environment, scratch_home, seed_workspace
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import FileSeed, ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.proactive import INITIATIVE_SOURCE
from dotagent.repair.night import SESSIONS_KEY, RepairSession, SessionLog
from dotagent.runtime import Runtime, close_runtime, open_runtime
from dotagent.scheduler import SCHEDULE_SOURCE
from dotagent.server import UI_SOURCE
from dotagent.store.db import Store
from dotagent.store.models import ApprovalRecord, EventRecord, RunRecord, ThreadRecord
from dotagent.tools.meta import FINISH_TOOL
from dotagent.tools.shell import read_login_env
from dotagent.undo.restore import UndoStep

pytestmark = pytest.mark.asyncio(loop_scope="module")

_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_TIME_LIMIT_S: float = 60.0
_DAY_S: float = 86_400.0


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def login_env() -> dict[str, str]:
    return await read_login_env(load_default_config().shell.login_env_timeout_s, ())


def _script(workspace: Path) -> list[ScriptedTurn]:
    return [
        ScriptedTurn(
            text="",
            calls=(
                ScriptedCall(
                    tool="edit_file", arguments={"path": str(workspace / "notes.txt"), "old": "Helo", "new": "Hello"}
                ),
            ),
        ),
        ScriptedTurn(
            text="",
            calls=(
                ScriptedCall(tool="read_file", arguments={"path": str(workspace / "notes.txt")}),
                ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "The greeting is fixed.", "success": True}),
            ),
        ),
    ]


async def _run(store: Store, thread: ThreadRecord, goal: str, source: str, parent: str | None) -> RunRecord:
    return await store.create_run(
        thread.id, goal, "task", SCRIPTED_MODEL, parent, source, "medium", "standard", None, "ask", False, None, None
    )


async def test_the_report_counts_sources_verified_finishes_asks_and_a_revert_that_rose(
    login_env: dict[str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    now: float = time.time()
    with scratch_home() as home, eval_environment(home, {}):
        runtime: Runtime = await open_runtime(eval_config(load_default_config()), login_env)
        workspace: Path = runtime.workspace
        try:
            await asyncio.to_thread(
                seed_workspace, workspace, [FileSeed(path="notes.txt", content="Helo, world\n", encoding="text")]
            )
            await runtime.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, _script(workspace)))
            manager: RunManager = RunManager(runtime)
            try:
                chat: RunRecord = await manager.start(
                    "Fix the greeting in notes.txt.", "task", SCRIPTED_MODEL, None, UI_SOURCE, None, None, "standard",
                    None, "ask", False, (),
                )  # fmt: skip
                async with asyncio.timeout(_TIME_LIMIT_S):
                    assert (await manager.wait(chat.id)).status == "done"
            finally:
                await manager.shutdown()
            store: Store = runtime.store
            thread: ThreadRecord = await store.create_thread("Work", "test")
            routine: RunRecord = await _run(store, thread, "Run the tests.", SCHEDULE_SOURCE, None)
            await store.add_event(
                routine.id, "proof_check", {"checks": [{"command": "make test", "by": "owner", "end": "passed"}]}
            )
            initiative: RunRecord = await _run(store, thread, "Tidy the inbox.", INITIATIVE_SOURCE, None)
            asked: ApprovalRecord = await store.create_approval(initiative.id, "shell", "rm -r old", "high", {})
            await store.decide_approval(asked.id, "approved", "web", "")
            helper: RunRecord = await _run(store, thread, "Sort the mail.", "delegate", initiative.id)
            unanswered: ApprovalRecord = await store.create_approval(
                helper.id, "ask_user", "Which folder?", "question", {}
            )
            await store.decide_approval(unanswered.id, "expired", "timeout", "")
            await store.create_decided_approval(routine.id, "shell", "ls", "low", {}, "approved", "yolo", "")
            # The repair night kept a fix for the owner to look at: a question put to them, no verified end.
            night: RepairSession = RepairSession(
                problem_id="prb_1", account="owner@example.com", session_id=None, started_at=now - _DAY_S,
                ended_at=now - _DAY_S + 600, rounds=1, input_tokens=0, output_tokens=0, cost_usd=0.0,
                end="needs_owner", pr_url="https://github.com/example/dot/pull/1", note="", window=None,
            )  # fmt: skip
            await store.kv_set(SESSIONS_KEY, SessionLog(sessions=(night,)).model_dump_json())
            measured: RunRecord = await _run(store, thread, "Score the agent.", EVAL_SOURCE, None)
            last_week: RunRecord = await _run(store, thread, "Run the tests.", SCHEDULE_SOURCE, None)
        finally:
            await close_runtime(runtime)
        connection: sqlite3.Connection = sqlite3.connect(db_path())
        try:
            for run_id in (routine.id, initiative.id, helper.id, measured.id):
                connection.execute(
                    "UPDATE runs SET status = 'done', finished_at = ?, created_at = ? WHERE id = ?",
                    (now - _DAY_S + 60, now - _DAY_S, run_id),
                )
            connection.execute(
                "UPDATE runs SET status = 'done', created_at = ?, finished_at = ? WHERE id = ?",
                (now - 10 * _DAY_S, now - 10 * _DAY_S + 60, last_week.id),
            )
            # The owner answered two minutes and five seconds after the question showed its step.
            connection.execute(
                "UPDATE approvals SET created_at = ?, decided_at = ? WHERE id = ?", (now - 500, now - 375, asked.id)
            )
            connection.commit()
        finally:
            connection.close()

        capsys.readouterr()
        assert await cmd_undo(UndoCommand(name="undo", run_id=chat.id, apply=True, force=False)) == 0
        store = await Store.open(db_path(), home / "shots")
        try:
            reverted: EventRecord | None = await store.last_event(chat.id, REVERTED_EVENT)
        finally:
            await store.close()
        assert reverted is not None
        assert reverted.data == {"how": "undo", "paths": [str(workspace / "notes.txt")]}
        capsys.readouterr()

        assert await cmd_autonomy_report(AutonomyReportCommand(name="autonomy-report", days=7)) == 0
        today: str = datetime.fromtimestamp(time.time()).strftime("%Y-%m-%d")
        assert capsys.readouterr().out.splitlines() == [
            "Autonomy scorecard, last 7 days: 4 tasks (chat 1, routine 1, initiative 1, nightly 1).",
            "Verified completion: 25.0% (1 of 4 tasks ended verified: a run done with its proof commands or goal check"
            " passed, or a repair pull request merged on its passed checks).",
            "Asks per task: 0.75 (3 questions put to you; those yolo, the reviewer or a permit answered are not"
            " counted).",
            "Revert rate: 25.0% (1 of 4 tasks had their changes taken back).",
            "Median time from evidence to decision: 2m 05s (over 1 answer of yours).",
            "WARNING: the revert rate rose week over week, from 0.0% (0 of 1 task) to 25.0% (1 of 4 tasks).",
            "Reverts counted: dotx undo --apply, Undo of a file on a run's page and a rewind that takes the files"
            f" back, on record since {today}. A git revert of a commit a run made is not counted.",
            "Plan pages: no task owed one (a plan or a ranked list the owner asked for).",
            "",
            "By source      tasks  verified  asks/task  reverted",
            "chat               1      0.0%       0.00    100.0%",
            "routine            1    100.0%       0.00      0.0%",
            "initiative         1      0.0%       2.00      0.0%",
            "nightly            1      0.0%       1.00      0.0%",
        ]


async def test_a_dotx_undo_that_fails_part_way_records_the_files_it_took_back(
    login_env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Item 2425: ``dotx undo --apply`` takes the files back one by one; when one fails, those taken back before it are
    on record as the run's revert, and the failure is still raised."""
    with scratch_home() as home, eval_environment(home, {}):
        runtime: Runtime = await open_runtime(eval_config(load_default_config()), login_env)
        workspace: Path = runtime.workspace
        first: Path = workspace / "first.txt"
        second: Path = workspace / "second.txt"
        script: list[ScriptedTurn] = [
            ScriptedTurn(
                text="",
                calls=(
                    ScriptedCall(tool="write_file", arguments={"path": str(first), "content": "one\n"}),
                    ScriptedCall(tool="write_file", arguments={"path": str(second), "content": "two\n"}),
                ),
            ),
            ScriptedTurn(
                text="",
                calls=(
                    ScriptedCall(tool="read_file", arguments={"path": str(first)}),
                    ScriptedCall(tool="read_file", arguments={"path": str(second)}),
                    ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "Both files are written.", "success": True}),
                ),
            ),
        ]
        try:
            await runtime.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, script))
            manager: RunManager = RunManager(runtime)
            try:
                run: RunRecord = await manager.start(
                    "Write two files.", "task", SCRIPTED_MODEL, None, UI_SOURCE, None, None, "standard", None, "ask",
                    False, (),
                )  # fmt: skip
                async with asyncio.timeout(_TIME_LIMIT_S):
                    assert (await manager.wait(run.id)).status == "done"
            finally:
                await manager.shutdown()
        finally:
            await close_runtime(runtime)
        real = cli_undo.apply_undo
        calls: list[str] = []

        def fails_on_the_second(steps: Sequence[UndoStep], root: Path) -> None:
            calls.extend(step.path for step in steps)
            if len(calls) > 1:
                raise UndoError("a change could not be taken back", {"path": calls[-1]})
            real(steps, root)

        monkeypatch.setattr(cli_undo, "apply_undo", fails_on_the_second)
        with pytest.raises(UndoError):
            await cmd_undo(UndoCommand(name="undo", run_id=run.id, apply=True, force=False))
        assert sorted(calls) == sorted([str(first), str(second)])
        taken, kept = Path(calls[0]), Path(calls[1])
        assert not await asyncio.to_thread(taken.exists) and await asyncio.to_thread(kept.exists)
        store: Store = await Store.open(db_path(), home / "shots")
        try:
            reverted: EventRecord | None = await store.last_event(run.id, REVERTED_EVENT)
        finally:
            await store.close()
        assert reverted is not None
        assert reverted.data == {"how": "undo", "paths": [str(taken)]}
