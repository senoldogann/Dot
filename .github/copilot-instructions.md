# Notes for GitHub's cloud coding agents

CLAUDE.md and REVIEW.md are the guide; read them first. What differs in GitHub's cloud:

- The machine is Linux: `scripts/check.sh` skips the checks that need a Mac. Say in the pull request whether the change
  touches the smoke tests, the iPhone app or the evals, and the lead runs them.
- Item numbers: use the ones the issue gives. `scripts/next_item.py` cannot see the branches and worktrees on the
  owner's Mac, so a number it gives here may be taken.
- One commit per item, titled `Item N: ...`. The commit hook's stamp and the pre-push review run on the owner's Mac:
  the lead takes the branch over, commits it through the hooks and reviews it. Never merge.
- Run nothing that reaches outside the runner but GitHub and the package registries.
