"""Item 2725: the one default model, which Dot's own work asks, and the models it falls back to."""

from pathlib import Path

from dotagent.config import ModelsConfig, load_config, load_default_config
from dotagent.llm.main_model import MainModel, whole_run_agent


def _models(**update: object) -> ModelsConfig:
    return load_default_config().models.model_copy(update=update)


def test_the_main_model_is_the_configured_one_until_a_choice_replaces_it_and_the_standby_models_stay() -> None:
    main: MainModel = MainModel(_models(main="ollama:a", standby=["openai:b", "ollama:a"]))
    assert main.current() == "ollama:a"
    main.choose("anthropic:claude-opus-5-5")
    assert main.current() == "anthropic:claude-opus-5-5"
    assert main.standby() == ("openai:b", "ollama:a")


def test_a_question_goes_to_the_runs_own_model_then_to_each_standby_model_once() -> None:
    main: MainModel = MainModel(_models(standby=["openai:b", "ollama:c"]))
    assert main.fallbacks(("ollama:c",)) == ("ollama:c", "openai:b")
    assert main.fallbacks() == ("openai:b", "ollama:c")


def test_an_older_files_main_model_that_answers_only_as_its_own_agent_still_loads_and_is_named(tmp_path: Path) -> None:
    """The review of item 2725: an older Dot let one of Zen's free models be the main model (item 558), and its file
    must still load; the model is named as one Dot's own work cannot ask, and the Claude plan's is not."""
    path: Path = tmp_path / "config.toml"
    path.write_text('[models]\nmain = "opencode:big-pickle"\n', encoding="utf-8")
    models: ModelsConfig = load_config(path).models
    assert MainModel(models).current() == "opencode:big-pickle"
    assert whole_run_agent("opencode:big-pickle") == "OpenCode's own agent"
    assert whole_run_agent("claude_code:opus") is None
    assert whole_run_agent("ollama:glm-5.3-flash:cloud") is None
