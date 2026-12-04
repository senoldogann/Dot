"""An agent's instruction file is on the human tier at any depth, and one the repository does not hold counts when a
change adds it (item 2597, the security review of #1715): every matcher that sorts a change by REVIEW.md's "Always
needs a human" list agrees. The pre-push review sends it to the strong model, never the small one; the repair night
waits for the owner on it; and the gate never takes it for prose alone."""

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

from dotagent.code_review import ReviewPlan, human_paths, review_plan, touches_human_path
from dotagent.config import CodeReviewConfig
from dotagent.repair.github import human_paths as repair_human_paths
from dotagent.repair.github import needs_the_owner
from dotagent.repair.night import PROTECTED

_ROOT: Path = Path(__file__).resolve().parents[2]
_REVIEW: str = (_ROOT / "REVIEW.md").read_text(encoding="utf-8")
_ADDED: tuple[str, ...] = (
    "docs/CLAUDE.md",
    "AGENTS.md",
    "CONTRIBUTING.md",
    "src/dotagent/skills/AGENTS.md",
    "docs/guides/CONTRIBUTING.md",
    # Another case: macOS's file system opens these as the instruction files.
    "docs/claude.md",
    "Agents.md",
)


def _prose_ci() -> ModuleType:
    spec = importlib.util.spec_from_file_location("prose_ci", _ROOT / "scripts" / "prose_ci.py")
    assert spec is not None and spec.loader is not None
    module: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


prose_ci: ModuleType = _prose_ci()


def _config() -> CodeReviewConfig:
    return CodeReviewConfig(
        model="claude_code:opus",
        effort="medium",
        fallback=["opencode_go:deepseek-v4.1-flash"],
        fallback_effort="high",
        high_risk=[],
        small_model="ollama:qwen3",
        small_max_lines=150,
        max_minutes=15,
    )


@pytest.mark.parametrize("added", _ADDED)
def test_a_change_that_adds_an_instruction_file_is_high_tier_and_gets_the_strong_review(added: str) -> None:
    human: bool = touches_human_path([added], human_paths(_REVIEW))
    assert human, added
    plan: ReviewPlan = review_plan(_config(), 3, human, False)
    assert not plan.small and plan.route == "security"
    assert "ollama:qwen3" not in [one.model for one in plan.tries]


@pytest.mark.parametrize("added", _ADDED)
def test_the_repair_night_waits_for_the_owner_on_an_instruction_file(added: str) -> None:
    assert needs_the_owner([added], PROTECTED) == (added,)
    assert needs_the_owner([added], repair_human_paths(_REVIEW)) == (added,)


@pytest.mark.parametrize("added", _ADDED)
def test_an_instruction_file_is_never_prose_alone(added: str) -> None:
    assert not prose_ci.is_prose(added)
    assert not prose_ci.prose_only(["docs/safety.md", added])


def test_a_page_whose_name_only_ends_like_one_stays_prose() -> None:
    assert prose_ci.is_prose("docs/NOTCLAUDE.md")
    assert not touches_human_path(["docs/NOTCLAUDE.md"], human_paths(_REVIEW))
