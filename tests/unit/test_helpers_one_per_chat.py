"""Item 2259: a bot sent work more than once is one helper of the run that sent it, as its run at work (else its newest)
stands; another run's helper in the same chat, and a helper of a chat of its own, each stay one."""

from dotagent.server.thread_sync import HelperView, one_per_chat
from dotagent.store.models import RunStatus


def _helper(run: str, parent: str, thread: str, status: RunStatus) -> HelperView:
    return HelperView(
        run_id=run,
        parent_run_id=parent,
        thread_id=thread,
        agent_id="agt_scout" if thread == "thr_scout" else None,
        agent_name="Scout" if thread == "thr_scout" else None,
        title=run,
        status=status,
        started_at=0.0,
        finished_at=None,
        provider="dot",
        model="m",
        effort=None,
        step=None,
        blocking=False,
        stop=f"/api/runs/{run}/cancel",
    )


def test_a_bot_sent_work_three_times_is_one_helper_as_its_run_at_work_stands() -> None:
    newest_first: list[HelperView] = [
        _helper("run_s3", "run_lead", "thr_scout", "done"),
        _helper("run_h1", "run_lead", "thr_h1", "running"),
        _helper("run_s2", "run_lead", "thr_scout", "running"),
        _helper("run_s1", "run_lead", "thr_scout", "done"),
        _helper("run_old", "run_before", "thr_scout", "done"),
    ]
    kept: list[str] = [helper.run_id for helper in one_per_chat(newest_first)]
    assert kept == ["run_s2", "run_h1", "run_old"], kept
