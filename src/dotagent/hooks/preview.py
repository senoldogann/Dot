"""The preview of a hook's setup (item 2869): a sample call built from the fields the owner named, and what the run
would be given of it, field by field: kept as it is, or kept with a secret masked. Nothing here starts work, reads the
hooks' file or touches the network; it is the same quoting a real call goes through
(:func:`dotagent.hooks.model.quoted_value`)."""

import json
import re
from typing import Literal

from pydantic import Field, JsonValue

from dotagent.core.types import FrozenModel, JsonObject
from dotagent.hooks.model import (
    MOST_FIELDS,
    NAME_CHARS,
    TEMPLATE_CHARS,
    Binding,
    call_words,
    check_fields,
    check_template,
    field_value,
    quoted_value,
)

# The nonce of the fence in a preview: no run reads it, so it is a plain word and not a random one.
PREVIEW_NONCE: str = "preview"
_SECRET_KEY: re.Pattern[str] = re.compile(
    r"(?i)(token|secret|passw(or)?d|api[_-]?key|apikey|authorization|credential|cookie|(^|[_-])key$)"
)
_ADDRESS_KEY: re.Pattern[str] = re.compile(r"(?i)(^|[_-])(url|link|href)$")
_EMAIL_KEY: re.Pattern[str] = re.compile(r"(?i)(^|[_-])e?mail$")
_NUMBER_KEY: re.Pattern[str] = re.compile(r"(?i)(^|[_-])(id|number|count|size|total)$")
# A value of the form a key of a service has, so the same masking a real call gets shows on it.
_SAMPLE_SECRET: str = "sk-sampleSAMPLEsample0123456789"
_SAMPLE_NUMBER: int = 42

type PreviewState = Literal["kept", "masked", "missing"]


class PreviewField(FrozenModel):
    """One named field: the value the sample call carries (``sent``), what the run reads of it (``shown``, quoted as a
    real call is), and whether Dot kept it as it was or masked a secret in it."""

    path: str
    state: PreviewState
    sent: str
    shown: str


class PreviewDraft(FrozenModel):
    """What the setup form holds so far: as much of a hook's draft as the preview needs. ``binding`` says whether a
    template is needed (a bot's hook has no other words); the name only heads the words the run would read."""

    name: str = Field(default="", max_length=NAME_CHARS)
    binding: Binding = "schedule"
    template: str = Field(default="", max_length=TEMPLATE_CHARS)
    fields: tuple[str, ...] = Field(default=(), max_length=MOST_FIELDS)


class HookPreview(FrozenModel):
    """What "Test with a sample" answers: the sample call, its fields as the run would be given them, and the words the
    run would read first. ``masks`` counts the fields with a secret masked."""

    sample: JsonObject
    fields: tuple[PreviewField, ...]
    masks: int
    words: str


def sample_value(path: str) -> JsonValue:
    """A value for the field at ``path``, from the key at its end: a secret's form for a key that names one, so the
    preview shows it masked; an address, an e-mail, a number or a few words for the rest."""
    key: str = path.rsplit(".", maxsplit=1)[-1]
    if _SECRET_KEY.search(key) is not None:
        return _SAMPLE_SECRET
    if _ADDRESS_KEY.search(key) is not None:
        return "https://example.com/sample"
    if _EMAIL_KEY.search(key) is not None:
        return "alex@example.com"
    if _NUMBER_KEY.search(key) is not None:
        return _SAMPLE_NUMBER
    return f"Sample {key.replace('_', ' ').replace('-', ' ')}"


def sample_body(fields: tuple[str, ...]) -> JsonObject:
    """A call's body with each of ``fields`` in it, at its dotted path. A field inside another that is named too wins
    over it, so the sample is always an object that holds every path."""
    body: JsonObject = {}
    for path in sorted(fields, key=lambda each: each.count(".")):
        keys: list[str] = path.split(".")
        into: JsonObject = body
        for key in keys[:-1]:
            inner: JsonValue = into.get(key)
            if not isinstance(inner, dict):
                inner = {}
                into[key] = inner
            into = inner
        into.setdefault(keys[-1], sample_value(path))
    return body


def _sent(value: JsonValue) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)


def preview_field(body: JsonObject, path: str) -> PreviewField:
    value: JsonValue | None = field_value(body, path)
    if value is None:
        return PreviewField(path=path, state="missing", sent="", shown="(missing)")
    shown: str = quoted_value(value)
    sent: str = _sent(value)
    # ``shown`` is JSON-quoted: it is masked when what is left of it, unquoted, is not what was sent.
    state: PreviewState = "kept" if json.loads(shown) == sent else "masked"
    return PreviewField(path=path, state=state, sent=sent, shown=shown)


def hook_preview(draft: PreviewDraft) -> HookPreview:
    """The preview of the hook ``draft`` describes, once its fields and template hold together as a hook's do
    (:func:`check_fields`, :func:`check_template`); an :class:`InvalidValueError` when they do not."""
    named: tuple[str, ...] = check_fields(draft.fields)
    words: str = check_template(draft.template, named, draft.binding)
    body: JsonObject = sample_body(named)
    shown: tuple[PreviewField, ...] = tuple(preview_field(body, path) for path in named)
    return HookPreview(
        sample=body,
        fields=shown,
        masks=sum(1 for each in shown if each.state == "masked"),
        words=call_words(draft.name.strip() or "Your hook", words, body, named, PREVIEW_NONCE),
    )
