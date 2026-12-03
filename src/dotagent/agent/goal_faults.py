"""The note a goal check that raised leaves under the goal check's mark (item 2502)."""

from dotagent.agent.review import UnusableAnswer
from dotagent.core.errors import DotError, ProviderFilterError, ProviderRefusalError, ProviderRefusedError
from dotagent.store.endings import GOAL_CHECK_UNAVAILABLE, MALFORMED_VERDICT_NOTE, PROVIDER_REFUSAL_NOTE


def goal_check_fault_note(error: DotError) -> str:
    """The note under the goal check's mark when the check raised ``error``: a provider that refused, an answer of the
    review model that holds no verdict after its own retry (:class:`UnusableAnswer`), or a check no model could answer,
    a provider's broken wire too (a body that is no JSON, a stream line cut), which is not the reviewer's answer. The
    words name the cause, so the end is not one ``unavailable``."""
    if isinstance(error, (ProviderRefusedError, ProviderRefusalError, ProviderFilterError)):
        return f"{PROVIDER_REFUSAL_NOTE} ({error.message})"
    if isinstance(error, UnusableAnswer):
        return f"{MALFORMED_VERDICT_NOTE} ({error.message})"
    return f"{GOAL_CHECK_UNAVAILABLE} ({error.message}); this answer is not verified."
