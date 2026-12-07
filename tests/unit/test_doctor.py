"""The doctor's review row: a review model that is the main model is a warning, never a failure."""

from dotagent.config import AppConfig, load_default_config
from dotagent.doctor import CheckResult, _review_row


def _same_review_as_main() -> AppConfig:
    config: AppConfig = load_default_config()
    return config.model_copy(update={"models": config.models.model_copy(update={"review": config.models.main})})


def test_the_main_model_as_review_model_is_a_warning_about_independence() -> None:
    config: AppConfig = _same_review_as_main()
    row: CheckResult = _review_row(config.models)
    assert (row.name, row.ok, row.required) == ("review model", False, False)
    assert "checks its own work" in row.detail


def test_another_review_model_is_no_warning() -> None:
    config: AppConfig = load_default_config()
    models = config.models.model_copy(update={"review": "anthropic:claude-opus-5-5"})
    row: CheckResult = _review_row(models)
    assert (row.ok, row.required) == (True, False)
