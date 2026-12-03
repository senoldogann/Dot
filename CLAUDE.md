# Dot

Dot is an always-on autonomous agent for macOS: a Python 3.13 package (`src/dotagent`, the `dotx` command) whose daemon
serves a REST API and a web UI (plain JavaScript modules and CSS under `src/dotagent/server/static/`, no build step), and
a Tauri desktop shell in Rust (`desktop/`). It runs with the owner's rights on their Mac, so a change is judged by what
it lets a run do as much as by how it reads.

Roadmap: `ROADMAP.md` stops at item 458; items after 458 are one file each under `roadmap/`, and `uv run python
scripts/roadmap_index.py` writes them as one table, newest first, in `roadmap/INDEX.md` (git does not keep it, item 2570).

## Goals and non-goals

- Goal: work on a goal until it is done, acting without asking, but stop for what it must not decide alone (money,
  credentials, public posts, messages sent for the owner, privilege, system settings) — in every mode but `yolo`, which
  asks nothing (item 443) but a payment, and in a chat Dot opened on its own initiative a message, a post or a release,
  in every mode but yolo (item 850), and in free mode, which the owner switches, nothing (item 922) but a payment, a
  task's post in the chat of a meeting Dot is in (item 1138) and a join of a meeting that is not the owner's own word
  (item 1150; Dot's own answers in a call, from its words alone, ask nothing); a payment waits for the owner's own yes
  in every mode and every run, one nobody watches too (item 2140) — record everything it does, and stop at once when
  told to.
  [Safety](docs/safety.md) is the contract.
- Non-goal: any platform but macOS (it depends on PyObjC and drives macOS's own applications).

## Checks

Point `DOT_HOME`, `DOT_LOG_DIR` and `DOT_CHROME_DIR` at throwaway folders first, so no test touches the owner's own Dot.
`tests/conftest.py` does it too for a variable left unset (item 1315) and fails a test whose `dot_home()`, `log_dir()` or
`plugins_dir()` is the owner's own; a run that holds `live`, `hosted`, `internet` or `desktop` tests keeps its variables.
While working, run the tests of what changed (`uv run pytest tests/unit/test_<x>.py tests/smoke/test_<y>.py -q`), not the
whole gate. Run the whole gate once, when the change is done; `.github/workflows/gate.yml` runs it again on the pull
request. On GitHub a pull request runs the Linux jobs alone (item 1886: the five macOS runners were what pull requests
waited on): the format check, the lint, mypy, `npm run check`, the item records and the unit tests Linux runs, and the
desktop checks and zizmor when their files change, and `ios.yml`'s `build` job alone when `ios/` or that workflow changes (the app and its tests
compile, once). The other macOS jobs (the gate's macOS unit and smoke tests, the browser
parts, ios.yml's short set) run on the push to main that merges it, each when the files changed since main was last
green can affect it (`scripts/python_ci.py`, `scripts/browser_ci.py`, ios.yml's paths; a decision that fails runs
everything). So `main`'s macOS run is where a break only macOS shows is seen: the issue "main is red on macOS" says
so (item 1899), and a red `main` is fixed before anything else is merged (a browser-suite red whose failed tests
each passed in another attempt at the commit is flaky and holds no merge, item 2477). The owner's Dot is updated only from a
commit `uv run python scripts/main_macos_green.py check` says is green. The whole browser suite (four parallel shards,
about half an hour) and the iPhone suite run each night and when asked (`gh workflow run browser.yml` or `ios.yml --ref <branch>`, a branch's macOS run before its pull
request merges). `-n auto` spreads the tests over the Mac's cores.

```bash
uv run ruff format --check src tests
uv run ruff check src tests
uv run mypy src
uv run pytest tests/unit -q -n auto
uv run dotx eval check
uv run pytest tests/smoke -q -n auto -m "not live and not browser and not internet and not desktop and not hosted"
npm run check
```

- On Linux (a cloud agent), `uv run pytest tests/unit` runs every unit test but those that need macOS
  ([Development](docs/development.md)); the smoke tests and `dotx eval check` need a Mac.
- A change to a tool, the policy or the loop: `dotx eval check` must pass.
- A change to a tool, the policy, the gate or the loop: `tests/unit/test_freedom_contract.py` must pass, and a yolo or free
  run must ask nothing new and deny nothing it allowed ([Freedom](docs/freedom.md)).
- A change the browser tests cover: add them with `-m "not live and not internet and not hosted and not desktop"`.
- `desktop/src-tauri`: `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, `cargo test`.
- A web UI change: `npm run check` (Biome, `tsc` over the JSDoc, `node --test tests/js`; `npm ci` once, Node 22 or later,
  a development requirement only), and click through the affected screen in a browser, on a phone-sized window too.

[CONTRIBUTING.md](CONTRIBUTING.md) has the conventions for code, tests and pull requests, and
[docs/development.md](docs/development.md) what each test marker needs and how the agent is measured.

## Conventions not to break

- A test calls no model and reaches nothing outside this Mac, except those marked `live`, `internet` and `hosted`.
- A change in what Dot does updates the page under `docs/` that describes it, in the same pull request.
- `PLAN.md`, `reports/` and `config.toml` are the owner's local files and are never committed.

## Review

[REVIEW.md](REVIEW.md) says what the code review looks for here. `.claude/hooks/pre-push-review.sh` runs that review
before every push, through Dot on the models the owner chose in Settings › Models › Code review (`[code_review]`, read by
`dotx review plan`; by default `claude_code:opus` of the owner's Claude plan, effort medium, then DeepSeek), in research
mode, so it reads the code and cannot change it, in a chat no list shows (a link and the chat search reach it); a review that no model gives a
verdict on, or that runs past its time limit, stops the push with "could not be reviewed"; its header says how to install and skip
it. That hook is the one review a change gets: `/code-review` or a review subagent is not run on top of it. A finding is fixed or answered and pushed again, and the hook reads only
the new commits. `/security-review` runs only when a change touches a path REVIEW.md lists under "Always needs a human".

## Keeping a change short (item 540)

A change that takes days is many pushes, each waiting on the review and the gate. What cuts them, no check cut:

- **One push per round.** Fix every finding and nit of a review together and push once; never push a nit alone. Run
  what changed first (`ruff`, `mypy`, the tests of its files) so that the gate finds nothing.
- **The approach before the code, for the policy, the shell guard and the sandbox.** Write in `roadmap/<item>.md` what
  must hold and what only asks. What must hold goes in the kernel (the sandbox profile, `[policy] sealed_paths`); the
  guard asks by the names it can read, and the docs say what it does not read. Do not chase spellings: each one closes
  one and opens the next (items 531 and 534 took eleven rounds each). The hook says when a branch has had three
  BLOCKs: stop, take the structural option or split the change.
- **The independent `/security-review` starts with the first push** of a change under "Always needs a human" (the
  brief is in REVIEW.md), beside the review and the gate rather than after them.
- **A pull request carries a batch (item 541).** What a session builds goes in one branch and one pull request, so that
  the review, the gate and the merge run once: several roadmap items, each its own commit `Item N: ...` with its own
  `roadmap/<n>.md` (and `changes/<n>.md` when what Dot does changes), the numbers taken together (`scripts/next_item.py
  3`); the roadmap's index is not committed (item 2570), so items added side by side never conflict. Merge a batch with `uv run python scripts/merge_pr.py <n> rebase`, so that each item stays one commit that can be
  reverted alone (a pull request of one item may be squashed: `squash`). Order the commits by item and say in the body which is which. Keep a part out of
  the batch when it needs the owner's look (a change under "Always needs a human" waiting on them must not hold the
  rest) or is a risk that should be reverted alone.
- **The item numbers** come from `uv run python scripts/next_item.py [count]`, run once (main, pull requests open and
  closed, every branch, commit and worktree on this Mac hold numbers; each call reserves what it gives for three days in
  the shared git directory, so a second call gives new ones, item 1891), and the pull request is made from the entries (`gh pr create
  --title "$(uv run python scripts/pr_body.py N M --title)" --body "$(uv run python scripts/pr_body.py N M)"`).
- **`main` does not require a branch up to date (item 944).** `scripts/merge_pr.py` merges once the checks passed,
  and brings the branch up to `main` first only when `main` changed one of its files since they ran, Markdown no
  test names aside (item 1863; exit 2: merge again once they pass). After a merge, look at `main`'s run of the gate
  for it before the next merge, and never cancel it: it is what shows a break only macOS sees (a pull request runs no
  macOS job, item 1886) and two pull requests that pass alone and break `main` together. A run of `main` shown as
  cancelled before it began was replaced by a newer waiting one (item 1011),
  whose run checks that merge too. A red `main` is fixed before anything else is merged: `scripts/merge_pr.py`
  refuses to merge over it (item 2100; a browser-suite red whose failed tests all passed in another attempt at the
  same commit does not hold merges, item 2477), but the pull request whose body says `Fixes-main-red: <run id>` for a run
  that is red now.
- **A test a change weakens says why (item 2100).** A removed or changed assertion, a removed test, a new skip,
  xfail, rerun or raised timeout is named, file by file, in a `Test-change:` line of a commit's body, with what the old
  assertion caught; the gate and the pre-push hook fail without it. A test the code broke is fixed in the code. Commits
  are made with the repository's hooks: one without the commit hook's stamp is refused ([Development](docs/development.md)).
- **Merging main** into a branch whose own change is unchanged costs no review (the hook sees it); do it when the
  branch is ready, never while a test run of the same worktree is going.
- **A failure that is not the change's** (a known flaky test, `main` red): rerun the job (`gh run rerun <id> --failed`)
  and say so in the pull request; fix `main` in the pull request that is blocked by it only when it is one line.
- **Browser tests**: the files of the screens touched (and `test_phone_*` when the layout changed); the whole suite
  runs at night.

## How much process a change needs

- Small: prose only (Markdown under `docs/` but the pages `scripts/prose_ci.py` lists, `ROADMAP.md`, `roadmap/`,
  `CHANGELOG.md`, `changes/`, comments), or under about 50 changed lines outside the "Always needs a human" paths. No `PLAN.md`, no
  review but the pre-push hook, the checks of what changed; push it. (CI still runs the whole gate for `roadmap/` and
  `changes/`: its item-records check is part of it, and only the Markdown nothing in the gate reads skips it; the
  Markdown a test or a script of the gate reads is listed in `scripts/prose_ci.py`.)
- A roadmap or changelog entry goes in the pull request of the change it records, not in a pull request of its own,
  in files of the change's own: `roadmap/<item>.md` and `changes/<item>.md` (their READMEs say how), not in ROADMAP.md
  or CHANGELOG.md, which changes made side by side would all write at the same lines.
- Everything else: done criteria (in `PLAN.md` when it takes several steps), the tests of what changed while working,
  the whole gate once at the end, the pre-push review, the pull request.
