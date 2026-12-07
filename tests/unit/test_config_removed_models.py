"""Item 2725: a ``config.toml`` written for a Dot that had a model for every role and kind of task still loads. The keys
those models were set under are ignored, named in one log line, and the settings that stay are read as before."""

from pathlib import Path

import pytest

from dotagent.config import load_config

_OLD_FILE: str = """
[models]
main = "anthropic:claude-opus-5-5"
vision = "ollama:gemma4:cloud"
fast = "ollama:gpt-oss:20b-cloud"
review = "openai:gpt-5.5"
check_other_family = "off"
instructions_writer = "anthropic:claude-sonnet-5-5"
standby = ["openai:gpt-5.5"]
kinds = { code = "anthropic:claude-opus-5-5", security = "openai:gpt-5.5" }

[harness]
proposer = "openai:gpt-5.5"
composer = "openai:gpt-5.5"
selector = "openai:gpt-5.5"
experience = "openai:gpt-5.5"

[initiative]
look_model = "anthropic:claude-opus-5-5"
"""


def test_a_file_that_still_names_a_model_per_role_or_kind_loads_and_the_models_that_stay_are_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[object] = []
    monkeypatch.setattr("dotagent.config.log.info", lambda event, **kwargs: seen.append(kwargs.get("keys")))
    path: Path = tmp_path / "config.toml"
    path.write_text(_OLD_FILE, encoding="utf-8")
    loaded = load_config(path)
    assert loaded.models.main == "anthropic:claude-opus-5-5"
    assert loaded.models.standby == ["openai:gpt-5.5"]
    for removed in ("vision", "fast", "review", "kinds", "check_other_family", "instructions_writer"):
        assert removed not in type(loaded.models).model_fields
    assert seen == [
        (
            "models.vision",
            "models.fast",
            "models.review",
            "models.kinds",
            "models.check_other_family",
            "models.instructions_writer",
            "harness.proposer",
            "harness.composer",
            "harness.selector",
            "harness.experience",
            "initiative.look_model",
        )
    ]
