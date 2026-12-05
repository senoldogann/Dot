"""A rolling token allowance for live eval runs, using the reports they already save."""

import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from dotagent.core.errors import EvalError
from dotagent.evals.reports import load_report
from dotagent.evals.results import EvalReport
from dotagent.llm.types import split_model_ref

_WEEK_S: int = 7 * 24 * 60 * 60


def weekly_tokens(reports: Sequence[EvalReport], now: float) -> dict[str, int]:
    """The input and output tokens of attempts completed in the last seven days, by the evaluated model's provider.

    Older reports only have a report-level timestamp; count their recorded attempts at that time.
    """
    oldest: float = now - _WEEK_S
    totals: dict[str, int] = {}
    for report in reports:
        if (reference := split_model_ref(report.model)) is None:
            continue
        provider: str = reference[0]
        for outcome in report.outcomes:
            when: float = report.finished_at if outcome.finished_at is None else outcome.finished_at
            if oldest <= when <= now:
                tokens: int = outcome.metrics.input_tokens + outcome.metrics.output_tokens
                totals[provider] = totals.get(provider, 0) + tokens
        for unscored in report.unscored:
            if oldest <= unscored.finished_at <= now:
                totals[provider] = totals.get(provider, 0) + unscored.tokens
    return totals


class WeeklyLimitReached(EvalError):
    """The provider cannot start a new eval attempt within its weekly allowance."""


@dataclass(frozen=True)
class WeeklyBudget:
    """The resolved cap and the reports that live evals save. Reading the spend is blocking."""

    directory: Path
    provider: str
    key: str
    cap: int

    @classmethod
    def for_model(cls, directory: Path, model: str, caps: Mapping[str, int]) -> "WeeklyBudget":
        reference: tuple[str, str] | None = split_model_ref(model)
        if reference is None:
            raise EvalError("a live eval model must name its provider", {"model": model})
        provider: str = reference[0]
        key: str = provider if provider in caps else "default"
        return cls(directory, provider, key, caps[key])

    def used(self) -> int:
        reports: list[EvalReport] = [load_report(path) for path in self.directory.glob("*.json")]
        return weekly_tokens(reports, time.time()).get(self.provider, 0)

    def ensure_available(self, used: int) -> None:
        if used >= self.cap:
            raise WeeklyLimitReached(
                f"weekly live eval limit for {self.provider}: {used:,} tokens spent; cap {self.cap:,}. "
                f"Raise eval.weekly_token_cap.{self.key} in config.toml or wait for older attempts to age out.",
                {"provider": self.provider, "weekly_tokens": used, "weekly_token_cap": self.cap},
            )
