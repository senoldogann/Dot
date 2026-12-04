"""The models of Dot's own work (item 232): the fast model, which writes the summaries of long runs first and reads
pages for the facts asked of them, the review model, which checks runs and draws their lessons, and the vision model,
which reads images for a model that cannot; and the standby models a run moves to when its own model cannot answer
(item 478). ``[models]`` names them, and Settings › Models chooses them while the daemon runs, which the config file
keeps too; so does it the model that looks for work on Dot's own initiative (``[initiative] look_model``, items 910 and
916), "" for the default model."""

from collections.abc import Collection, Mapping, Sequence
from typing import Literal

from dotagent.config import TASK_KINDS, HarnessConfig, ModelReference, ModelsConfig, TaskKind
from dotagent.core.logs import get_logger
from dotagent.llm.families import model_family
from dotagent.llm.types import answers_role

log = get_logger(__name__)

type ModelRole = Literal["fast", "review", "vision"]
# The roles of the improvement loop (item 390, ``[harness]``): each a single question, on the review model unless one is
# named for it.
type LearningRole = Literal["proposer", "composer", "selector", "experience"]
LEARNING_ROLES: tuple[LearningRole, ...] = ("proposer", "composer", "selector", "experience")


def learning_of(harness: HarnessConfig) -> dict[LearningRole, str]:
    """The model ``[harness]`` names for each role of the improvement loop, "" for the review model."""
    return {
        "proposer": harness.proposer,
        "composer": harness.composer,
        "selector": harness.selector,
        "experience": harness.experience,
    }


# ``[models] check_other_family``: "" picks a model of another family per run from the owner's own models (item 2114),
# "off" turns the check off, any other value names the one model to check with (item 1929).
OTHER_FAMILY_AUTO: str = ""
OTHER_FAMILY_OFF: str = "off"


def independent_model(worker: str, checker: str) -> str | None:
    """Return the configured checker when both lineages are known and differ."""
    if checker in (OTHER_FAMILY_AUTO, OTHER_FAMILY_OFF):
        return None
    worker_family: str | None = model_family(worker)
    checker_family: str | None = model_family(checker)
    if worker_family is None or checker_family is None or worker_family == checker_family:
        return None
    return checker


def check_candidates(
    review: str, standby: Sequence[str], kinds: Mapping[TaskKind, str], kind_order: Sequence[TaskKind]
) -> tuple[str, ...]:
    """The owner's models an automatic other-family check may ask (item 2114), in the order it asks them: the review
    model, the standby models, then the task models in ``kind_order``; each once. A model is one when its family is
    known and its provider answers review questions (``answers_role``), as Settings offers for the check model (items
    1929 and 2088). They are models the owner configured, so their keys or plan are the owner's."""
    named: tuple[str, ...] = (review, *standby, *(kinds[kind] for kind in kind_order if kind in kinds))
    return tuple(
        model
        for model in dict.fromkeys(named)
        if model != "" and model_family(model) is not None and answers_role("review", model.partition(":")[0].strip())
    )


def other_family_chain(worker: str, setting: str, candidates: Sequence[str], usual: Sequence[str]) -> tuple[str, ...]:
    """The models a check of ``worker``'s work asks in turn, each when the one before cannot answer for a while; empty
    when no model of another family can be asked, so the usual goal check runs and a helper is not checked.

    ``setting`` "off" asks none; a named model is asked alone, when its family and the worker's are known and differ
    (item 1929); "" (automatic, item 2114) asks the ``candidates`` of another family than the worker's, then the
    ``usual`` goal check's models (the review model and the standby ones), so a check whose other-family models are all
    spent is still made, as before item 2114."""
    if setting == OTHER_FAMILY_OFF:
        return ()
    if setting != OTHER_FAMILY_AUTO:
        named: str | None = independent_model(worker, setting)
        return () if named is None else (named,)
    family: str | None = model_family(worker)
    if family is None:
        return ()
    others: tuple[str, ...] = tuple(model for model in candidates if model_family(model) != family)
    if not others:
        return ()
    return tuple(dict.fromkeys((*others, *usual)))


def no_other_family_reason(worker: str, setting: str, candidates: Sequence[str]) -> str | None:
    """Why :func:`other_family_chain` asks no model for ``worker``'s work (item 2612: the check skipped 81 of 81 times
    on the owner's Dot), in a sentence; ``None`` when a model of another family is among the ``candidates`` (the
    automatic check then still needs its provider's key or plan, which the daemon reads and this does not)."""
    if setting == OTHER_FAMILY_OFF:
        return 'the check is switched off ([models] check_other_family = "off")'
    worker_family: str | None = model_family(worker)
    if setting != OTHER_FAMILY_AUTO:
        if independent_model(worker, setting) is not None:
            return None
        return (
            f"the check model {setting} ({model_family(setting) or 'family unknown'}) is not of another known family "
            f"than {worker} ({worker_family or 'family unknown'})"
        )
    if worker_family is None:
        return f"{worker} is of a family Dot does not know, so no model can be told to be of another one"
    if not candidates:
        return "no model of the owner's can check: none of [models] review, standby or kinds is of a known family"
    if all(model_family(model) == worker_family for model in candidates):
        return (
            f"every model the automatic check may ask ([models] review, standby and kinds: {', '.join(candidates)}) is "
            f"of {worker}'s family, {worker_family}"
        )
    return None


class ModelRoles:
    """The models of Dot's own work, as the config file named them when the runtime was built or as the owner chose them
    since (:meth:`choose`). One per runtime, read as each call is made, so that a choice holds from the next call on."""

    def __init__(self, models: ModelsConfig, look: str, learning: Mapping[LearningRole, str]) -> None:
        self._models: dict[ModelRole, ModelReference] = {
            "fast": models.fast,
            "review": models.review,
            "vision": models.vision,
        }
        self._standby: tuple[ModelReference, ...] = tuple(models.standby)
        self._kinds: dict[TaskKind, ModelReference] = dict(models.kinds)
        self._alternate_check: str = models.check_other_family
        self._writer: str = models.instructions_writer
        self._look: str = look
        self._learning: dict[LearningRole, str] = {role: learning[role] for role in LEARNING_ROLES}

    def fast(self) -> ModelReference:
        return self._models["fast"]

    def review(self) -> ModelReference:
        return self._models["review"]

    def vision(self) -> ModelReference:
        return self._models["vision"]

    def standby(self) -> tuple[ModelReference, ...]:
        """The models a run moves to, in their order, when its own model cannot answer (``[models] standby``)."""
        return self._standby

    def kind_model(self, kind: TaskKind) -> str:
        """The model a run of ``kind`` starts on when none is chosen for it (``[models] kinds``, item 1889); "" for
        none, the run then starting on the default model."""
        return self._kinds.get(kind, "")

    def choose_kind(self, kind: TaskKind, model: str) -> None:
        """Have a run of ``kind`` start on ``model`` ("" for the default one) from the next such run on (item 1889)."""
        if model == "":
            self._kinds.pop(kind, None)
        else:
            self._kinds[kind] = model
        log.info("kind_model_set", kind=kind, model=model)

    def alternate_check(self) -> str:
        """``[models] check_other_family`` as the owner last chose it: "" automatic, "off", or a model."""
        return self._alternate_check

    def check_candidates(self) -> tuple[str, ...]:
        """The owner's models the automatic other-family check may ask, in order (:func:`check_candidates`)."""
        return check_candidates(self.review(), self._standby, self._kinds, TASK_KINDS)

    def check_chain(self, worker: str, usable: Collection[str]) -> tuple[str, ...]:
        """The models a check of ``worker``'s goal or result asks in turn (:func:`other_family_chain`), the automatic
        check's candidates limited to ``usable`` (those whose provider has its key or is the owner's Claude plan); empty
        for the usual check."""
        return other_family_chain(
            worker,
            self._alternate_check,
            tuple(model for model in self.check_candidates() if model in usable),
            (self.review(), *self._standby),
        )

    def choose_alternate_check(self, model: str) -> None:
        """Use the owner's newly saved choice for subsequent runs."""
        self._alternate_check = model
        log.info("alternate_check_model_set", model=model)

    def writer(self) -> str:
        """The model that writes a new bot's instructions (``[models] instructions_writer``, item 2149); "" is the main
        model."""
        return self._writer

    def choose_writer(self, model: str) -> None:
        """Have ``model`` ("" for the main one) write bots' instructions from the next draft on (item 2149)."""
        self._writer = model
        log.info("instructions_writer_set", model=model)

    def look(self) -> str:
        """The model of the run that looks for work on Dot's own initiative (``[initiative] look_model``); "" is the
        default model."""
        return self._look

    def choose_look(self, model: str) -> None:
        """Have ``model`` ("" for the default one) look for work from the next look on (item 916); one under way keeps
        its own."""
        self._look = model
        log.info("look_model_set", model=model)

    def learning(self, role: LearningRole) -> str:
        """The model named for ``role`` of the improvement loop (``[harness] <role>``), "" when it plays on the review
        model."""
        return self._learning[role]

    def learning_model(self, role: LearningRole) -> ModelReference:
        """The model that plays ``role`` of the improvement loop: the one named for it, else the review model."""
        named: str = self._learning[role]
        return named if named != "" else self.review()

    def choose_learning(self, role: LearningRole, model: str) -> None:
        """Have ``model`` ("" for the review model) play ``role`` of the improvement loop from its next question on
        (item 1033); a question under way keeps its own."""
        self._learning[role] = model
        log.info("learning_model_set", role=role, model=model)

    def after_review(self, own: Sequence[ModelReference] = ()) -> tuple[ModelReference, ...]:
        """The models a question of Dot's own learning goes to, in turn, when the review model declines it or cannot
        answer (item 649): ``own``, the model of the run it is about, then the standby models; each once."""
        return tuple(dict.fromkeys((*own, *self._standby)))

    def choose(self, role: ModelRole, model: ModelReference) -> None:
        """Have ``model`` do the work of ``role`` from the next call on; the calls under way keep theirs."""
        self._models[role] = model
        log.info("role_model_set", role=role, model=model)

    def choose_standby(self, models: Sequence[ModelReference]) -> None:
        """Have a run whose own model cannot answer move to ``models``, in their order, from the next such move on (item
        478); none ends such a run with its model's error. A run that moved already keeps the model it moved to."""
        self._standby = tuple(models)
        log.info("standby_models_set", models=list(models))

    def applied(self, models: ModelsConfig) -> ModelsConfig:
        """``models`` with the models of Dot's own work and the standby models as they are now."""
        return models.model_copy(
            update={
                "fast": self.fast(),
                "review": self.review(),
                "vision": self.vision(),
                "standby": list(self._standby),
                "kinds": dict(self._kinds),
                "check_other_family": self.alternate_check(),
                "instructions_writer": self.writer(),
            }
        )
