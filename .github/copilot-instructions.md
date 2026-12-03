# Notes for GitHub's cloud coding agents

CLAUDE.md, REVIEW.md and CONTRIBUTING.md are the guide; read them first. What differs in GitHub's cloud:

- The machine is Linux. Run what Linux runs: `uv run ruff format --check src tests`, `uv run ruff check src tests`,
  `uv run mypy src`, `uv run pytest tests/unit -q -n auto` (the macOS-only files skip themselves) and `npm run check`.
  The smoke tests, the iPhone app and `dotx eval check` need a Mac: say in the pull request which of them the change
  touches, and the lead runs them.
- Item numbers: use the ones the issue gives. `scripts/next_item.py` cannot see the branches and worktrees on the
  owner's Mac, so a number it gives here may be taken.
- One commit per item, titled `Item N: ...`, with its `roadmap/<n>.md` (and `changes/<n>.md` when what Dot does
  changes) and `roadmap/INDEX.md` from `uv run python scripts/roadmap_index.py`. The commit hook's stamp and the
  pre-push review run on the owner's Mac: the lead takes the branch over, commits it through the hooks and reviews it.
  Never merge.
- Run nothing that reaches outside the runner but GitHub and the package registries, and no test that calls a model.
