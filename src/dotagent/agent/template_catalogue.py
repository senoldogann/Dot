"""The catalogue of ready-made bots from outside Dot (item 2286): templates of two open collections of Grok Bot
profiles, read into Dot's form by ``scripts/build_template_catalogue.py`` at pinned commits and shipped as
``template_catalogue.json``, with their notice in ``LICENSE-template-catalogue.txt``. Each names its source, and its
bot is made with the tools it names, never every tool (``template_profile``)."""

import json
from functools import cache
from importlib import resources

from pydantic import TypeAdapter, ValidationError

from dotagent.agent.template_profile import CatalogueTemplate
from dotagent.agent.templates import TEMPLATES, AgentTemplate
from dotagent.core.errors import ConfigError, NotFoundError

_FILE: str = "template_catalogue.json"
_ADAPTER: TypeAdapter[tuple[CatalogueTemplate, ...]] = TypeAdapter(tuple[CatalogueTemplate, ...])


@cache
def catalogue() -> tuple[CatalogueTemplate, ...]:
    """The catalogue's templates, in the gallery's order; read and checked once. A file that does not hold templates
    of the catalogue's form, or holds an id twice or one of Dot's own, is an error of the package."""
    text: str = resources.files("dotagent.agent").joinpath(_FILE).read_text(encoding="utf-8")
    try:
        templates: tuple[CatalogueTemplate, ...] = _ADAPTER.validate_python(json.loads(text))
    except (ValidationError, json.JSONDecodeError) as exc:
        raise ConfigError(
            "the template catalogue Dot ships cannot be read", {"file": _FILE, "error": str(exc)}
        ) from exc
    ids: list[str] = [template.id for template in templates]
    own: set[str] = {template.id for template in TEMPLATES}
    if len(set(ids)) != len(ids) or own.intersection(ids):
        raise ConfigError("the template catalogue Dot ships repeats an id", {"file": _FILE})
    return templates


def find_any_template(template_id: str) -> AgentTemplate:
    """Dot's own template of ``template_id``, else the catalogue's."""
    found: AgentTemplate | None = next(
        (each for each in (*TEMPLATES, *catalogue()) if each.id == template_id),
        None,
    )
    if found is None:
        raise NotFoundError("agent template not found", {"template_id": template_id})
    return found
