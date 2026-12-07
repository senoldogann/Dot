"""The one model of Dot's work (item 2725). A run uses the model it was sent with: the composer's, the chat's or the
bot's own where one is chosen, else the main model, ``[models] main`` or the one the owner made the default since. Dot's
own background work (a summary, a title, a check of a run, a lesson, a description of a picture, a bot's instructions,
a look for work) and a helper run on that main model too; the models a run moves to when its own cannot answer are
``[models] standby``, kept in the config file alone."""

from collections.abc import Sequence

from dotagent.config import ModelReference, ModelsConfig
from dotagent.core.logs import get_logger
from dotagent.llm.types import WHOLE_RUN_AGENTS, answers_single_question, split_model_ref

log = get_logger(__name__)


class MainModel:
    """The default model, as the config file named it when the runtime was built or as the owner made it since
    (:meth:`choose`). One per runtime, read as each call is made, so that a choice holds from the next call on."""

    def __init__(self, models: ModelsConfig) -> None:
        self._main: ModelReference = models.main
        self._standby: tuple[ModelReference, ...] = tuple(models.standby)
        agent: str | None = whole_run_agent(models.main)
        if agent is not None:
            # An older Dot let one of Zen's free models be the main model beside the models of its own work (item 558).
            # The file still loads and a task runs on it as before; a question of Dot's own work asked of it cannot be
            # answered, and `dotx doctor` fails its row with the fix.
            log.warning(
                "main_model_answers_only_as_agent",
                model=models.main,
                agent=agent,
                fix="choose another default model in the message box's model menu or with dotx setup",
            )

    def current(self) -> ModelReference:
        """The model a run that names none starts on, and the one Dot's own work asks."""
        return self._main

    def choose(self, model: ModelReference) -> None:
        """Make ``model`` the default from the next call on; the calls under way keep theirs."""
        self._main = model
        log.info("main_model_set", model=model)

    def standby(self) -> tuple[ModelReference, ...]:
        """The models a run moves to, in their order, when its own model cannot answer (``[models] standby``)."""
        return self._standby

    def fallbacks(self, own: Sequence[ModelReference] = ()) -> tuple[ModelReference, ...]:
        """The models a question of Dot's own work goes to, in turn, when the main model declines it or cannot answer
        (item 649): ``own``, the model of the run it is about, then the standby models; each once."""
        return tuple(dict.fromkeys((*own, *self._standby)))


def whole_run_agent(model: ModelReference) -> str | None:
    """The agent program ``model`` answers only as (one of Zen's free models: OpenCode's own agent), which no single
    question of Dot's own work can reach; ``None`` for a model that answers them, the Claude plan's included."""
    split: tuple[str, str] | None = split_model_ref(model)
    if split is None or answers_single_question(split[0]):
        return None
    return WHOLE_RUN_AGENTS[split[0]]
