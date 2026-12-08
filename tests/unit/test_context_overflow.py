"""Unit tests for provider-agnostic context-overflow detection, ceiling parsing and recovery (item 2925)."""

from __future__ import annotations

import pytest

from dotagent.agent.loop import (
    ContextTooSmallError,
    _context_overflow,
    _effective_context_tokens,
    _overflow_targets,
    _reported_context_limit,
    _shrunk_for_overflow,
)
from dotagent.config import CONTEXT_TOKENS, load_default_config
from dotagent.core.errors import ProviderHttpError
from dotagent.llm.router import ModelRef
from dotagent.llm.types import ToolSpec


@pytest.mark.parametrize(
    ("status", "message", "body"),
    [
        (400, "provider answered HTTP 400: Invalid request: prompt is too long: 215000 tokens > 200000 maximum", ""),
        (400, "provider answered HTTP 400: BadRequestError: This model's maximum context length is 128000 tokens", ""),
        (400, "provider answered HTTP 400: Input is too long for requested model", ""),
        (413, "provider answered HTTP 413: Request is too large for this model (205000 tokens)", ""),
        (400, "provider answered HTTP 400: Request exceeds the model's maximum context window of 131072", ""),
        (400, "provider answered HTTP 400: failed", '{"error":{"code":"prompt_too_long","message":"too long"}}'),
        (422, "provider answered HTTP 422: failed", '{"error":{"type":"input_too_long","message":"too long"}}'),
    ],
)
def test_context_overflow_matches_wrapped_provider_messages_and_codes(status: int, message: str, body: str) -> None:
    error = ProviderHttpError(message, status, {"response_body": body} if body else {})
    assert _context_overflow(error) is True


@pytest.mark.parametrize(
    ("status", "message", "body"),
    [
        (429, "provider answered HTTP 429: prompt is too long", ""),
        (
            413,
            "provider answered HTTP 413: Request too large for model on tokens per minute (TPM): "
            "Limit 6000, Requested 9000",
            "",
        ),
        (413, "provider answered HTTP 413: Rate limit exceeded for input tokens per minute", ""),
        (400, "provider answered HTTP 400: max_tokens: 16000 > 8192 output limit", ""),
        (400, "provider answered HTTP 400: invalid tool schema", ""),
        (500, "provider answered HTTP 500: context length exceeded", ""),
    ],
)
def test_context_overflow_ignores_non_overflow_errors(status: int, message: str, body: str) -> None:
    error = ProviderHttpError(message, status, {"response_body": body} if body else {})
    assert _context_overflow(error) is False


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("provider answered HTTP 400: prompt is too long: 215000 tokens > 200000 maximum", 200_000),
        ("provider answered HTTP 400: This model's maximum context length is 128,000 tokens.", 128_000),
        (
            "provider answered HTTP 400: The input token count (150000) "
            "exceeds the maximum number of tokens allowed (131072).",
            131_072,
        ),
        ("provider answered HTTP 400: Request exceeds the model's maximum context window of 65536", 65_536),
        ("provider answered HTTP 400: prompt is too long", None),
        ("provider answered HTTP 400: maximum context length is 1000000", None),
        ("provider answered HTTP 400: maximum context length is 128", None),
    ],
)
def test_reported_context_limit_extracts_bounded_token_ceilings(message: str, expected: int | None) -> None:
    error = ProviderHttpError(message, 400, {})
    assert _reported_context_limit(error) == expected


def test_overflow_targets_include_reported_limit_and_gentler_fallbacks() -> None:
    assert _overflow_targets(CONTEXT_TOKENS, 140_000, 128_000) == (128_000, 70_000, 105_000, 123_200)
    assert _overflow_targets(CONTEXT_TOKENS, 100_000, None) == (50_000, 75_000, 88_000)
    # When reported limit exceeds estimated (underestimate), skip it and shrink below estimated.
    assert _overflow_targets(CONTEXT_TOKENS, 150_000, 200_000) == (75_000, 112_500, 132_000)


async def test_shrunk_for_overflow_falls_back_to_gentler_target_and_remembers_ceiling() -> None:
    error = ProviderHttpError(
        "provider answered HTTP 400: Invalid request: prompt is too long: 140000 tokens > 128000 maximum",
        400,
        {},
    )
    tried: list[int] = []

    async def fake_fit(target: int, _offered: tuple[ToolSpec, ...]) -> int:
        tried.append(target)
        # First target (128k) doesn't shrink below 140k; half (70k) raises ContextTooSmallError; 75% (105k) succeeds.
        if target == 128_000:
            return 140_000
        if target == 70_000:
            raise ContextTooSmallError("too small", {})
        return 92_000

    learned: dict[str, int] = {}
    reduced = await _shrunk_for_overflow(
        error, False, CONTEXT_TOKENS, 140_000, (), fake_fit, learned, "anthropic:sonnet"
    )
    assert reduced == 92_000
    assert tried == [128_000, 70_000, 105_000]
    assert learned == {"anthropic:sonnet": 128_000}


async def test_shrunk_for_overflow_does_not_guess_ceiling_when_error_names_none() -> None:
    error = ProviderHttpError("provider answered HTTP 400: prompt is too long", 400, {})

    async def fake_fit(target: int, _offered: tuple[ToolSpec, ...]) -> int:
        return target - 1_000

    learned: dict[str, int] = {}
    reduced = await _shrunk_for_overflow(
        error, False, CONTEXT_TOKENS, 100_000, (), fake_fit, learned, "anthropic:sonnet"
    )
    assert reduced == 49_000
    assert learned == {}


def test_effective_context_tokens_uses_learned_ceiling_for_cloud_model() -> None:
    config = load_default_config()
    ref = ModelRef(provider="anthropic", model="claude-sonnet-4-5")
    assert _effective_context_tokens(config, ref, {}) == CONTEXT_TOKENS
    assert _effective_context_tokens(config, ref, {ref.label: 128_000}) == 128_000
