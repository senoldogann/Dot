"""A checker must be from a known family different from the worker's; the automatic check picks one (item 2114)."""

import pytest

from dotagent.agent.goal_chain import usable_candidates
from dotagent.config import TASK_KINDS
from dotagent.llm.roles import check_candidates, independent_model, other_family_chain


@pytest.mark.parametrize(
    ("worker", "checker", "eligible"),
    [
        ("claude_code:opus", "anthropic:claude-sonnet-5-5", False),
        ("ollama:deepseek-v4:cloud", "openrouter:deepseek/deepseek-v4", False),
        ("antigravity:gemini-3.8-flash-high", "google:gemini-3.8-pro", False),
        ("anthropic:claude-opus-5-5", "opencode_go:deepseek-v4.1-flash", True),
        ("ollama:local-experiment", "anthropic:claude-opus-5-5", False),
        ("anthropic:claude-opus-5-5", "", False),
    ],
)
def test_independence_uses_lineage_across_connectors(worker: str, checker: str, eligible: bool) -> None:
    assert independent_model(worker, checker) == (checker if eligible else None)


def test_the_automatic_check_takes_the_owners_models_of_a_known_family_that_answer_reviews() -> None:
    assert check_candidates(
        "claude_code:opus",
        ("google:gemini-3.8-flash", "opencode:kimi-free", "ollama:local-experiment", "claude_code:opus"),
        {"code": "openai:gpt-6", "security": "claude_code:fable"},
        TASK_KINDS,
    ) == ("claude_code:opus", "google:gemini-3.8-flash", "claude_code:fable", "openai:gpt-6")


@pytest.mark.parametrize(
    ("worker", "setting", "chain"),
    [
        # Automatic: the candidates of another family, then the usual check's models.
        (
            "opencode_go:deepseek-v4.1-flash",
            "",
            ("claude_code:opus", "google:gemini-3.8-flash", "opencode_go:deepseek-v4.1-flash"),
        ),
        ("claude_code:sonnet", "", ("google:gemini-3.8-flash", "claude_code:opus", "opencode_go:deepseek-v4.1-flash")),
        # No candidate of another family, or a worker of no known family: the usual check, no helper check.
        ("ollama:local-experiment", "", ()),
        ("claude_code:sonnet", "off", ()),
        ("claude_code:sonnet", "openai:gpt-6", ("openai:gpt-6",)),
        ("anthropic:claude-opus-5-5", "claude_code:opus", ()),
    ],
)
def test_the_check_chain_follows_the_setting(worker: str, setting: str, chain: tuple[str, ...]) -> None:
    candidates: tuple[str, ...] = ("claude_code:opus", "google:gemini-3.8-flash")
    usual: tuple[str, ...] = ("claude_code:opus", "opencode_go:deepseek-v4.1-flash")
    assert other_family_chain(worker, setting, candidates, usual) == chain


def test_a_single_family_leaves_its_own_runs_unchecked() -> None:
    assert other_family_chain("anthropic:claude-opus-5-5", "", ("claude_code:opus",), ("claude_code:opus",)) == ()


def test_the_automatic_check_asks_only_models_whose_key_the_owner_has_or_the_claude_plan() -> None:
    candidates: tuple[str, ...] = ("google:gemini-3.8-flash", "openai:gpt-6", "claude_code:opus")
    assert usable_candidates(candidates, frozenset({"google"})) == ("google:gemini-3.8-flash", "claude_code:opus")
    assert usable_candidates(candidates, frozenset()) == ("claude_code:opus",)
