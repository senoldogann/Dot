"""The local pull request reviewer (item 2428, docs/pr-review.md): every ``[pr_review] interval_minutes`` while the
daemon runs, each open pull request with a commit not reviewed yet is read by a fresh, read-only Claude Code session on
the owner's plan, in a clean worktree of its own; Dot posts the findings as inline comments and the ``dot/review``
commit status itself. The model never holds a way to GitHub: what a pull request's words ask of it can reach no write.

The parts: :mod:`.model` (the records), :mod:`.rounds` and :mod:`.findings` (the decisions, pure), :mod:`.brief` (what
the session is told), :mod:`.github` and :mod:`.session` (the adapters to ``gh``, ``git`` and ``claude``),
:mod:`.state` (what is kept under ``DOT_HOME``) and :mod:`.job` (one pass over the open pull requests)."""

# The commit status the reviewer writes on each head it reviews.
STATUS_CONTEXT: str = "dot/review"
