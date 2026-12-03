# Dot

Dot is an always-on autonomous agent for macOS: a Python 3.13 package (`src/dotagent`, the `dotx` command) whose daemon
serves a REST API and a web UI (plain JavaScript and CSS under `src/dotagent/server/static/`, no build step), and a
Tauri desktop shell (`desktop/`). It runs with the owner's rights, so a change is judged by what it lets a run do as
much as by how it reads.

- Goal: work on a goal until it is done without asking, but stop for what it must not decide alone (money, credentials,
  public posts, messages sent for the owner, privilege, system settings); record everything; stop at once when told.
  What each mode still asks is [docs/freedom.md](docs/freedom.md), held by `tests/unit/test_freedom_contract.py`: a
  payment always waits for the owner's yes, and a change must not make a yolo or free run ask more or deny more.
  [docs/safety.md](docs/safety.md) describes each limit.
- Non-goal: any platform but macOS.

## Checks

```bash
uv run ruff format --check src tests
uv run ruff check src tests
uv run mypy src
uv run pytest tests/unit -q -n auto
uv run dotx eval check
uv run pytest tests/smoke -q -n auto -m "not live and not browser and not internet and not desktop and not hosted"
npm run check
```

- While working, run the tests of what changed; the whole gate once, at the end.
- Point `DOT_HOME`, `DOT_LOG_DIR` and `DOT_CHROME_DIR` at throwaway folders before any test run or `dotx`: a run
  holding `live`, `hosted`, `internet` or `desktop` tests keeps the folders it is given, for every test in it.
- A change to a tool, the policy, the gate or the loop: run `uv run dotx eval check` and
  `tests/unit/test_freedom_contract.py` here; a pull request runs neither.
- Browser tests: the files of the screens touched (`test_phone_*` when the layout changed), with
  `-m "not live and not internet and not hosted and not desktop"`; all: `gh workflow run browser.yml --ref <branch>`.
- A web UI change: also click through the screen in a browser, on a phone-sized window too.
- `desktop/src-tauri`: `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, `cargo test`.
- [CONTRIBUTING.md](CONTRIBUTING.md): conventions. [docs/development.md](docs/development.md): markers, gate, releases.

## Items and pull requests

- `uv run python scripts/next_item.py <count>`: a batch's item numbers, taken once.
- One commit per item, `Item N: ...`, in item order, with `roadmap/<n>.md`; when what Dot does changes, also
  `changes/<n>.md` and its `docs/` page or a `Docs: none (<why>)` trailer. Never `ROADMAP.md` or `CHANGELOG.md`.
- `uv run python scripts/roadmap_index.py` writes `roadmap/INDEX.md` (not committed).
- Commit through the hooks: `cp .claude/hooks/commit-msg.sh "$(git rev-parse --git-path hooks)/commit-msg"` once.
- `gh pr create --title "$(uv run python scripts/pr_body.py N M --title)" --body "$(uv run python scripts/pr_body.py N M)"`
- Merge with `uv run python scripts/merge_pr.py <n> rebase` (`squash` for one item).

## Judgment

- Small (prose, or under about 50 lines outside REVIEW.md's "Always needs a human"): the checks of what changed and
  the pre-push review. Else: done criteria (`PLAN.md` for several steps), the whole gate, the review, the pull request.
- A session's work is one branch and one pull request; keep out a part that needs the owner's look or should be
  revertable alone.
- The pre-push hook's review against [REVIEW.md](REVIEW.md) is the one review: no `/code-review` or review subagent on
  top. Fix every finding of a round, push once. "Always needs a human" also gets `/security-review` from the first push.
- Policy, shell guard, sandbox: write what must hold in `roadmap/<item>.md` first; enforce it in the kernel (sandbox
  profile, `[policy] sealed_paths`), not by chasing spellings. After three BLOCKs, restructure or split.
- A test the code broke is fixed in the code; a weakened test names why in a `Test-change:` line.
- After a merge, watch `main`'s gate run; never cancel it. A failure not the change's: `gh run rerun <id> --failed`
  and say so; fix `main` in the blocked pull request only when it is one line.
- Merge `main` into a branch when it is ready, never during a test run in the same worktree.
- `PLAN.md`, `reports/` and `config.toml` are the owner's local files: never commit them.
