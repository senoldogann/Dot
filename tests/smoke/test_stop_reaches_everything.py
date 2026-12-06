"""Stop reaches everything (item 2706): the Stop of a run ends what the run started, at once, and leaves a record.

Dot's promise is that it can be stopped at once (docs/overview.md). A run is more than its own loop: a shell command
with a child process of its own, a wait that runs a check again and again, and a helper run with a command of its own
all go on by themselves if a Stop does not reach them. Each of the three below is started the way a run starts them
(a scripted model plays the run, no network, no model service), and the Stop is pressed as the route of the daemon
presses it: ``RunManager.stop`` and then ``record_stopped`` (``POST /runs/{id}/cancel``, ``routes_runs.cancel_run``).

Within :data:`STOP_WITHIN_S` seconds of the Stop each test asserts that

* the run has ended, as ``cancelled`` with the result "The run was stopped." (the ``stopped`` of the owner's words);
* no process of what it started is alive: the shell, the child the shell started, the check the wait ran, the command of
  the helper (a process that has exited and waits to be reaped is not alive);
* the helper's run is ``cancelled`` too, before its parent's end is stored;
* each run has a recorded event that says it was stopped (``stopped_from`` for the run the Stop was pressed on, the end
  of the run for each).

Dot runs the command with ``/bin/zsh``, which a Linux box may not have: where it is missing, ``/bin/bash`` stands in for
it (``_shell_stand_in``), the one thing the tests change.
"""

import asyncio
import importlib.util
import os
import signal
import sys
import types
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator, Sequence
from contextlib import asynccontextmanager, contextmanager, suppress
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
import pytest_asyncio

from dotagent.agent.manager import RunManager
from dotagent.agent.stop_record import STOPPED_FROM_EVENT, record_stopped
from dotagent.config import AppConfig, load_default_config
from dotagent.evals.runner import SCRIPTED_MODEL, eval_config, eval_environment, scratch_home
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.llm.types import ChatRequest, DeltaSink, ModelInfo, ModelReply
from dotagent.policy import paths as policy_paths
from dotagent.runtime import Runtime, close_runtime, open_runtime
from dotagent.server import UI_SOURCE
from dotagent.store.endings import RESULT_STOPPED
from dotagent.store.models import EventRecord, RunRecord
from dotagent.tools.shell import read_login_env

pytestmark = [
    pytest.mark.asyncio(loop_scope="module"),
    # The test reads /proc to see which processes are left, so it runs where Linux's /proc is (the pull request's Linux
    # smoke shards); macOS has none.
    pytest.mark.skipif(not Path("/proc/self/stat").exists(), reason="reads /proc, which only Linux has"),
]

WAIT_S: float = 40.0
HAS_SANDBOX: bool = Path("/usr/bin/sandbox-exec").exists()
# How long after the Stop everything has to be over.
STOP_WITHIN_S: float = 10.0
# The event that a run's end is recorded in (the last it writes).
RUN_FINISHED_EVENT: str = "run_finished"
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
# What the goal of a run starts with: the scripted model told apart by it plays that run.
_SHELL_GOAL: str = "STOP-SHELL"
_WAIT_GOAL: str = "STOP-WAIT"
_HELPER_PARENT_GOAL: str = "STOP-PARENT"
_HELPER_GOAL: str = "STOP-HELPER"


def _call(tool: str, **arguments: object) -> ScriptedTurn:
    return ScriptedTurn(text="", calls=(ScriptedCall(tool=tool, arguments=dict(arguments)),))


class _ByGoal:
    """One scripted model for each goal: the run whose goal starts with a name is played by the script of the name."""

    def __init__(self, scripts: dict[str, Sequence[ScriptedTurn]]) -> None:
        self._plays: dict[str, ScriptedProvider] = {
            name: ScriptedProvider(_PROVIDER, turns) for name, turns in scripts.items()
        }

    @property
    def name(self) -> str:
        return _PROVIDER

    async def complete(self, request: ChatRequest, sink: DeltaSink) -> ModelReply:
        first: str = next((message.content for message in request.messages if message.role == "user"), "")
        for name, plays in self._plays.items():
            if first.startswith(name):
                return await plays.complete(request, sink)
        raise AssertionError(f"no script plays a run that starts {first[:40]!r}")

    async def model_info(self, model: str) -> ModelInfo:
        return await next(iter(self._plays.values())).model_info(model)

    async def list_models(self) -> tuple[ModelInfo, ...]:
        return await next(iter(self._plays.values())).list_models()

    async def aclose(self) -> None:
        return None


def _folder_of_linux(folder: str) -> Path | None:
    """``policy.paths._folder_path`` where ``F_GETPATH`` is missing (macOS's): the folder as ``realpath`` has it."""
    return Path(os.path.realpath(folder)) if Path(folder).is_dir() else None


_MACOS_FRAMEWORKS: tuple[str, ...] = (
    "AppKit", "Quartz", "Foundation", "ApplicationServices", "ScreenCaptureKit", "objc", "PyObjCTools",
    "PyObjCTools.AppHelper", "Vision", "CoreFoundation", "CoreMedia", "AVFoundation", "LaunchServices", "HIServices",
    "CoreServices",
)  # fmt: skip


class _Framework(types.ModuleType):
    """A macOS framework that is not here: any name asked of it is a stand-in, so that the desktop's modules import."""

    def __getattr__(self, name: str) -> Any:
        if name.startswith("__"):
            raise AttributeError(name)
        stand_in: Any = type(name, (), {}) if name.startswith("NS") else MagicMock(name=name)
        setattr(self, name, stand_in)
        return stand_in


@contextmanager
def _frameworks_stood_in() -> Iterator[None]:
    """Where macOS's frameworks are not (Linux), stand in for them, and take the modules that imported them out of
    ``sys.modules`` again at the end, so that no other test sees them half there. On a Mac nothing is done."""
    if importlib.util.find_spec("AppKit") is not None:
        yield
        return
    before: set[str] = set(sys.modules)
    for name in _MACOS_FRAMEWORKS:
        sys.modules[name] = _Framework(name)
    try:
        yield
    finally:
        for name in _MACOS_FRAMEWORKS:
            sys.modules.pop(name, None)
        for name in set(sys.modules) - before:
            module: Any = sys.modules[name]
            if name.startswith("dotagent.desktop") or any(
                isinstance(value, _Framework) for value in vars(module).values()
            ):
                sys.modules.pop(name, None)


@pytest.fixture(scope="module")
def _mac_stand_ins() -> Iterator[None]:
    """What a Linux box lacks of the Mac, for the module: ``/bin/bash`` for ``/bin/zsh`` (Dot starts the command, and
    reads the login environment, with the path) and ``realpath`` for the kernel's name of a folder (the policy reads
    the owner's protected folders with it). Module-wide, because the login environment is read once for the module.
    Nothing changes on a Mac."""
    patch: pytest.MonkeyPatch = pytest.MonkeyPatch()
    if not Path("/bin/zsh").exists():
        started = asyncio.create_subprocess_exec

        async def start(program: str, *rest: str, **options: object) -> asyncio.subprocess.Process:
            return await started("/bin/bash" if program == "/bin/zsh" else program, *rest, **options)  # type: ignore[arg-type]

        patch.setattr(asyncio, "create_subprocess_exec", start)
    if not hasattr(os, "O_EVTONLY"):
        patch.setattr(policy_paths, "_folder_path", _folder_of_linux)
    try:
        with _frameworks_stood_in():
            yield
    finally:
        patch.undo()


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def login_env(_mac_stand_ins: None) -> dict[str, str]:
    return await read_login_env(load_default_config().shell.login_env_timeout_s, ())


@asynccontextmanager
async def _session(login_env: dict[str, str], model: _ByGoal) -> AsyncIterator[tuple[Runtime, RunManager, Path]]:
    with scratch_home() as home, eval_environment(home, {}):
        config: AppConfig = eval_config(load_default_config())
        if not HAS_SANDBOX:
            # The macOS sandbox is the Mac's: a Linux box runs the commands without it (it plays no part in a Stop).
            off: dict[str, bool] = {"sandbox": False, "sandbox_unattended": False}
            config = config.model_copy(update={"shell": config.shell.model_copy(update=off)})
        runtime: Runtime = await open_runtime(config, login_env)
        try:
            await runtime.router.register(_PROVIDER, model)
            manager: RunManager = RunManager(runtime)
            try:
                yield runtime, manager, home
            finally:
                await manager.shutdown()
        finally:
            await close_runtime(runtime)


async def _until(
    check: Callable[[], Awaitable[bool]] | Callable[[], bool], what: str, within_s: float = WAIT_S
) -> None:
    """Wait until ``check`` holds; a timeout fails the test, saying what was waited for."""

    async def holds() -> bool:
        found: bool | Awaitable[bool] = check()
        return found if isinstance(found, bool) else await found

    try:
        async with asyncio.timeout(within_s):
            while not await holds():  # noqa: ASYNC110 - polls processes and the store, which have nothing to wait on
                await asyncio.sleep(0.05)
    except TimeoutError:
        pytest.fail(f"timed out waiting for: {what}")


async def _start(manager: RunManager, goal: str) -> RunRecord:
    return await manager.start(
        goal, "task", SCRIPTED_MODEL, None, UI_SOURCE, None, None, "standard", None, "yolo", False, ()
    )


async def _press_stop(runtime: Runtime, manager: RunManager, run_id: str) -> None:
    """The Stop the daemon's route presses: ``POST /runs/{id}/cancel`` (``routes_runs.cancel_run``)."""
    await manager.stop(run_id)
    await record_stopped(runtime.bus, [run_id], "api")


# ------------------------------------------------------------------------------------------------------- processes


def _state_of(pid: int) -> str | None:
    """The state letter of process ``pid`` in /proc (``None`` when it is gone): ``Z`` is one that exited and waits to be
    reaped."""
    try:
        stat: str = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except (FileNotFoundError, ProcessLookupError):
        return None
    return stat.rsplit(")", 1)[1].split()[0]


def alive(pid: int) -> bool:
    return _state_of(pid) not in (None, "Z", "X")


def alive_with(token: str) -> list[int]:
    """The processes that are alive and have ``token`` in their command line."""
    found: list[int] = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit() or int(entry.name) == os.getpid():
            continue
        with suppress(OSError):
            if token.encode() in (entry / "cmdline").read_bytes() and alive(int(entry.name)):
                found.append(int(entry.name))
    return found


def _pid_of(file: Path) -> int | None:
    try:
        return int(file.read_text(encoding="utf-8").strip())
    except (FileNotFoundError, ValueError):
        return None


async def _pids_written(*files: Path) -> list[int]:
    """The pids the command wrote into ``files``, once all are written and alive."""
    found: list[int] = []

    def written() -> bool:
        pids: list[int | None] = [_pid_of(file) for file in files]
        found[:] = [pid for pid in pids if pid is not None]
        return len(found) == len(files) and all(alive(pid) for pid in found)

    await _until(written, "the command wrote its pids")
    return found


def _kill_leftovers(pids: Sequence[int]) -> None:
    """Whatever a failed test left: killed, so that the box is not left with a 10 minute sleep."""
    for pid in pids:
        with suppress(ProcessLookupError, PermissionError):
            os.killpg(pid, signal.SIGKILL)
        with suppress(ProcessLookupError, PermissionError):
            os.kill(pid, signal.SIGKILL)


def _a_command_with_a_child(directory: Path, token: str) -> str:
    """A long command that starts a child of its own, as ``npm run dev`` or ``make -j`` do: it writes its own pid and
    the child's, and both sleep ten minutes. ``token`` is in the command line of the shell."""
    return f"sleep 600 & echo $! > {directory}/{token}.child; echo $$ > {directory}/{token}.shell; sleep 600; : {token}"


# ---------------------------------------------------------------------------------------------------------- events


async def _events(runtime: Runtime, run_id: str) -> list[EventRecord]:
    return await runtime.store.list_events(run_id, 0, 1000)


async def _ended_stopped(runtime: Runtime, manager: RunManager, run_id: str) -> RunRecord:
    """The run once it ended, within :data:`STOP_WITHIN_S` of the Stop: ``cancelled``, the result of a plain stop."""
    try:
        async with asyncio.timeout(STOP_WITHIN_S):
            ended: RunRecord = await manager.wait(run_id)
    except TimeoutError:
        status: str = (await runtime.store.get_run(run_id)).status
        pytest.fail(f"run {run_id} is still {status} {STOP_WITHIN_S:g} s after the Stop")
    assert (ended.status, ended.result) == ("cancelled", RESULT_STOPPED), (ended.status, ended.result)
    return ended


def _kinds(events: Sequence[EventRecord]) -> list[str]:
    return [event.kind for event in events]


async def _left_a_record(runtime: Runtime, run_id: str, who: str, pressed: bool) -> None:
    """``run_id`` left its record of the Stop: ``stopped_from`` when the Stop was pressed on it (a helper is stopped by
    its parent's Stop, which the owner did not press on it), and, for every run, ``run_finished`` as the last event with
    the run's end in it."""
    events: list[EventRecord] = await _events(runtime, run_id)
    kinds: list[str] = _kinds(events)
    if pressed:
        assert STOPPED_FROM_EVENT in kinds, f"{who} has no {STOPPED_FROM_EVENT} event: {kinds}"
    assert kinds and kinds[-1] == RUN_FINISHED_EVENT, f"{who} did not record its end last: {kinds[-3:]}"
    assert events[-1].data.get("status") == "cancelled", f"{who} recorded its end as {events[-1].data}"


# ------------------------------------------------------------------------------------------------------------ tests


async def test_a_stop_ends_a_long_command_and_the_child_it_started(login_env: dict[str, str]) -> None:
    token: str = f"stopshell{uuid.uuid4().hex[:10]}"
    with scratch_home() as directory:
        roles = _ByGoal({_SHELL_GOAL: [_call("shell", command=_a_command_with_a_child(directory, token))]})
        pids: list[int] = []
        try:
            async with _session(login_env, roles) as (runtime, manager, _home):
                run: RunRecord = await _start(manager, _SHELL_GOAL)
                pids = await _pids_written(directory / f"{token}.shell", directory / f"{token}.child")
                await _press_stop(runtime, manager, run.id)
                await _ended_stopped(runtime, manager, run.id)
                await _until(
                    lambda: not any(alive(pid) for pid in pids) and not alive_with(token),
                    f"the shell and its child {pids} are gone",
                    STOP_WITHIN_S,
                )
                await _left_a_record(runtime, run.id, "the run of the command", True)
        finally:
            _kill_leftovers(pids)


async def test_a_stop_ends_a_long_wait_and_the_checks_it_runs(login_env: dict[str, str]) -> None:
    token: str = f"stopwait{uuid.uuid4().hex[:10]}"
    roles: _ByGoal = _ByGoal(
        {_WAIT_GOAL: [_call("wait_until", command=f"test -f /nonexistent/{token}", every_s=2, within_minutes=30)]}
    )
    async with _session(login_env, roles) as (runtime, manager, _home):
        run: RunRecord = await _start(manager, _WAIT_GOAL)
        await _until(lambda: _called(runtime, run.id, "wait_until"), "the run waits")
        await _press_stop(runtime, manager, run.id)
        await _ended_stopped(runtime, manager, run.id)
        await _until(lambda: not alive_with(token), "no check of the wait is alive", STOP_WITHIN_S)
        # The wait does not run another check after the Stop: nothing with the token appears in the next seconds.
        await asyncio.sleep(3.0)
        assert alive_with(token) == []
        await _left_a_record(runtime, run.id, "the run of the wait", True)


async def _called(runtime: Runtime, run_id: str, tool: str) -> bool:
    return any(event.data.get("tool") == tool for event in await runtime.store.events_of_kind(run_id, "tool_call", 20))


async def test_a_stop_ends_the_helper_run_and_its_command(login_env: dict[str, str]) -> None:
    token: str = f"stophelper{uuid.uuid4().hex[:10]}"
    with scratch_home() as directory:
        roles: _ByGoal = _ByGoal(
            {
                _HELPER_PARENT_GOAL: [_call("delegate", goal=f"{_HELPER_GOAL} job")],
                _HELPER_GOAL: [_call("shell", command=_a_command_with_a_child(directory, token))],
            }
        )
        pids: list[int] = []
        try:
            async with _session(login_env, roles) as (runtime, manager, _home):
                parent: RunRecord = await _start(manager, _HELPER_PARENT_GOAL)
                pids = await _pids_written(directory / f"{token}.shell", directory / f"{token}.child")
                (helper,) = await runtime.store.list_child_runs(parent.id)
                await _press_stop(runtime, manager, parent.id)
                ended: RunRecord = await _ended_stopped(runtime, manager, parent.id)
                stopped: RunRecord = await runtime.store.get_run(helper.id)
                assert (stopped.status, stopped.result) == ("cancelled", RESULT_STOPPED), (
                    f"the helper run is {stopped.status} after the Stop of the run that started it"
                )
                assert stopped.finished_at is not None and ended.finished_at is not None
                assert stopped.finished_at <= ended.finished_at, "the helper ended after its parent"
                await _until(
                    lambda: not any(alive(pid) for pid in pids) and not alive_with(token),
                    f"the helper's command and its child {pids} are gone",
                    STOP_WITHIN_S,
                )
                await _left_a_record(runtime, parent.id, "the run that delegated", True)
                await _left_a_record(runtime, helper.id, "the helper run", False)
        finally:
            _kill_leftovers(pids)
