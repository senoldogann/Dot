"""What a schedule's run records for its next firings to replay (item 2742): only the leading batches an allowlist
takes (links, tabs and menu items, the goal's own words in a search box, Enter there), each starting where the one
before left the tab; a parameter's value read again from the goal; a chain bound once two runs made it alike. Pure
functions on snapshot text."""

from dotagent.browser.job_replay import (
    JobBinding,
    JobCandidate,
    JobRecording,
    ParamSpan,
    after_run,
    goal_digest,
    goal_params,
    goal_place,
    job_chain,
    replay_note,
    report_of,
    values_of,
)
from dotagent.browser.site_actions import Draft, SiteAction, TrailEntry, action_of, trail_entry
from dotagent.browser.snapshot import SnapshotLine, parse_snapshot
from dotagent.browser.types import Step

_PAGE: str = """- main:
  - navigation:
    - link "Listings" [ref=e2]
    - tab "Newest" [ref=e3]
  - search:
    - searchbox "Search" [ref=e5]
    - textbox "Note" [ref=e6]
    - button "Apply" [ref=e7]
    - checkbox "Remote only" [ref=e8]"""
_GOAL: str = "Look at the newest React developer listings and say which one is first."
_HOME: str = "https://jobs.example/home"
_LIST: str = "https://jobs.example/listings"
_FOUND: str = "https://jobs.example/results?q=React+developer"


def _lines() -> tuple[SnapshotLine, ...]:
    return tuple(parse_snapshot(_PAGE))


def _entry(steps: list[Step], urls: tuple[str, str], flags: tuple[str, ...]) -> TrailEntry:
    return trail_entry(steps, _lines(), urls, flags, frozenset())


_OPEN_LIST: TrailEntry = _entry([Step(action="click", ref="e2")], (_HOME, _LIST), ())
_SEARCH: TrailEntry = _entry(
    [Step(action="fill", ref="e5", text="React developer"), Step(action="press", ref="e5", key="Enter")],
    (_LIST, _FOUND),
    (),
)


def _chain_after(entry: TrailEntry) -> tuple[TrailEntry, ...]:
    return job_chain((_OPEN_LIST, _SEARCH, entry), _GOAL, 10)


def test_the_chain_keeps_links_tabs_and_a_search_with_the_goal_s_words() -> None:
    newest: TrailEntry = _entry([Step(action="click", ref="e3")], (_FOUND, _FOUND), ())
    assert _chain_after(newest) == (_OPEN_LIST, _SEARCH, newest)


def test_the_chain_ends_at_a_button_a_box_a_field_that_is_no_search_or_a_flag() -> None:
    for step in (
        Step(action="click", ref="e7"),
        Step(action="check", ref="e8"),
        Step(action="fill", ref="e6", text="React developer"),
        Step(action="press", ref="e6", key="Enter"),
        Step(action="press", ref="e5", key="Control+Enter"),
    ):
        assert _chain_after(_entry([step], (_FOUND, _FOUND), ())) == (_OPEN_LIST, _SEARCH), step
    flagged: TrailEntry = _entry([Step(action="click", ref="e3")], (_FOUND, _FOUND), ("public_post",))
    assert _chain_after(flagged) == (_OPEN_LIST, _SEARCH)


def test_the_chain_ends_where_the_tab_moved_between_batches_or_the_site_changed() -> None:
    elsewhere: TrailEntry = _entry([Step(action="click", ref="e3")], ("https://jobs.example/other", _FOUND), ())
    assert _chain_after(elsewhere) == (_OPEN_LIST, _SEARCH)
    away: TrailEntry = _entry([Step(action="click", ref="e3")], (_FOUND, "https://ads.example/x"), ())
    assert _chain_after(away) == (_OPEN_LIST, _SEARCH)
    # A first page with a query (an account, a workspace) records nothing.
    queried: TrailEntry = _entry([Step(action="click", ref="e2")], (f"{_HOME}?authuser=1", _LIST), ())
    assert job_chain((queried, _SEARCH), _GOAL, 10) == ()


def test_a_written_text_counts_only_when_it_stands_once_in_the_goal_at_word_boundaries() -> None:
    assert goal_place("React developer", _GOAL) == _GOAL.index("React developer")
    assert goal_place("eact develop", _GOAL) is None
    assert goal_place("in", "Look in the inbox") is None
    assert goal_place("the", "the newest of the listings") is None
    typed: TrailEntry = _entry(
        [Step(action="fill", ref="e5", text="Senior Rust"), Step(action="press", ref="e5", key="Enter")],
        (_LIST, _FOUND),
        (),
    )
    assert job_chain((_OPEN_LIST, typed), _GOAL, 10) == (_OPEN_LIST,)


def test_a_parameter_is_read_again_from_the_goal_and_not_from_another_goal() -> None:
    values, spans = goal_params((_OPEN_LIST, _SEARCH), _GOAL)
    assert values == {"text1": "React developer"}
    action: SiteAction = action_of((_OPEN_LIST, _SEARCH), _draft(values), 1)
    assert [param.name for param in action.params] == ["text1"]
    assert values_of(_binding(spans), _GOAL) == {"text1": "React developer"}
    assert values_of(_binding(spans), _GOAL.replace("newest", "oldest")) is None


def test_a_chain_binds_on_the_second_run_alike_and_a_new_one_waits() -> None:
    assert after_run(None, "a" * 64, "b" * 64) == "wait"
    waiting: JobRecording = JobRecording(
        schedule_id="sch_1",
        binding=None,
        candidate=JobCandidate(steps_sha256="a" * 64, goal_sha256="b" * 64, run_id="run_1", seen_at=1.0),
    )
    assert after_run(waiting, "a" * 64, "b" * 64) == "bind"
    assert after_run(waiting, "c" * 64, "b" * 64) == "wait"
    assert after_run(waiting, "a" * 64, "d" * 64) == "wait"


def test_the_note_says_where_the_replay_stopped_and_no_page_text() -> None:
    action: SiteAction = action_of((_OPEN_LIST, _SEARCH), _draft({"text1": "React developer"}), 1)
    assert "all 3 steps on jobs.example went through in 1.2 s" in replay_note(report_of(action, 2, None, 1.23))
    stopped: str = replay_note(report_of(action, 1, "not_found", 0.5))
    assert "steps 1 to 1 of 3 went through" in stopped and "before step 2" in stopped
    assert "Listings" not in stopped and "React" not in stopped
    assert "no step was sent" in replay_note(report_of(action, 0, "refused", 0.1))


def _draft(params: dict[str, str]) -> Draft:
    return Draft(name="job-sch_1", description="Recorded", params=params, run_id="run_1", tainted=False, created_at=1.0)


def _binding(spans: tuple[ParamSpan, ...]) -> JobBinding:
    return JobBinding(
        site="jobs.example",
        name="job-sch_1",
        version=1,
        file_sha256="0" * 64,
        steps_sha256="1" * 64,
        goal_sha256=goal_digest(_GOAL),
        params=spans,
        run_ids=("run_1", "run_2"),
        bound_at=1.0,
    )
