# Development

```bash
uv sync
npm ci
uv run playwright install chromium webkit   # Playwright's Chromium (the browser tests, `dotx doctor`'s browser check) and Safari's engine
scripts/check.sh                   # the gate's checks that run on this machine
```

The web app runs directly from its source modules in a clean checkout. For the packaged interface, run
`npm run build:web` and restart the daemon. The entry and its versioned pieces are kept at startup along with the
other pages. To read and debug the original modules when the bundle is present, start with `DOT_WEB_SOURCE=1`.
Use that setting for existing browser tests that import an original module by name after a local build.
The browser smoke compares cold source and bundled openings on localhost; run it with
`uv run pytest -s tests/smoke/test_web_bundle.py` after installing the browser tools above.

A guard that fails says what to do; its message is the rule. What no check holds:

- A batch of items is one pull request, opened from the items' records: `gh pr create --title "$(uv run python
  scripts/pr_body.py N M --title)" --body "$(uv run python scripts/pr_body.py N M)"`.
- Merge only with `uv run python scripts/merge_pr.py <n> rebase` (`squash` for one item): it alone refuses a red gate.
  Only the gate (`ci`) blocks a merge (the owner's decision of 2026-12-06), and the gate runs no browser test and no
  iPhone UI test. What runs when: a pull request runs the fast Linux checks, and one that touches `ios/` also gets one
  compile of the iPhone app on one macOS runner before it merges (`ios.yml`; not for drafts or forks, no secrets, early
  feedback and not a merge requirement; the owner's decision of 2026-12-09, item 3013). The long browser, iPhone UI and
  macOS suites run only at night and when asked (the owner's decision of 2026-12-06, evening, item 2723), and a nightly
  agent with the night's runs finds what the day broke. A red `ios.yml`, `browser.yml` or `smoke-macos.yml` run on main
  opens a fix item "<workflow> is red on main" and holds no merge. A flaky UI test that failed and then passed at the
  same commit goes on `tests/quarantine.toml` (`scripts/quarantine.py add` takes the two runs as proof): it still runs and is reported, its failure does not turn
  the job red, and it leaves after 20 passes in a row; fixing it at its root stays a top item. A small
  `Fixes-main-red:` pull request with a `Local-checks:` line merges without its own full CI (`scripts/fast_lane.py`
  says when). After a merge, look at main's run of the gate before the next one, and never cancel it: a pull request
  runs Linux jobs (the checks, the portable offline smoke tests of item 2703, and the desktop checks and zizmor when
  their files change) and one macOS job, the iPhone engine's `swift test` when it changes what the engine reads (the
  gate's `engine` job, item 2971), and no browser or iPhone UI test (the iPhone compile above is `ios.yml`'s own job,
  outside the gate). It runs only the unit and smoke test files its
  change can reach (item 2740, `scripts/test_impact.py`): those whose tests ran code of, or read, a changed file in
  main's last full run, which the gate records and keeps as a map in the Actions cache; everything runs when there is
  no map or the change touches what every test sees (a conftest, the lock, `pyproject.toml`, the gate). Main's push
  runs every test, so a test the selection missed is caught there. `uv run python scripts/test_impact.py plan --map
  <map> --base origin/main` prints what a branch would run. Main's run waits six minutes on Linux before it
  asks for a macOS runner, so a newer push replaces it (item 2714), and it runs the Linux smoke shards on the merged
  tip, the unit tests and the smoke tests that need macOS. Separate from the gate, `ios.yml` compiles the iPhone app
  and its test bundles on a review-ready pull request from this repository that changes native files, the workflow
  itself or the chat shard checker. It checks the String Catalog but does not run the app tests, upload the build
  or become a merge requirement. Drafts and forks do not get a Mac runner here; a newer push or a change back to
  draft cancels an older compile. Main's `ios.yml` push runs the engine's tests and the app build as before. The
  night runs the rest on macOS: `browser.yml` every browser test, `ios.yml` the iPhone app's unit
  and UI tests and its end to end. The `chat-detail` and `settings-detail` iOS shards run the fixture-based UI tests
  for those screens. The end-to-end settings job also runs the daemon walk against its throwaway local daemon and
  scripted model. `smoke-macos.yml` runs all the offline smoke tests (where a break only macOS shows in a
  portable one is seen; its red run opens the fix item "smoke-macos is red on main", its green run closes it). A
  branch's whole night before it merges: `gh workflow run browser.yml --ref <branch>`, `gh workflow run ios.yml --ref
  <branch>` and `gh workflow run smoke-macos.yml --ref <branch>`; its gate's macOS jobs: `gh workflow run gate.yml
  --ref <branch>`. In a burst of merges less than six minutes apart no run reaches macOS until the burst ends: a deploy
  waits for it.
- The owner's Dot is updated only from a green gate and a green night: `uv run python scripts/main_macos_green.py
  check` exits 0 when the gate's run of main's newest commit passed and the newest completed scheduled or manual run on
  main of each of `browser.yml`, `ios.yml` and `smoke-macos.yml` ended in success (a cancelled run is skipped, one
  still going is not waited for, and a workflow with no such run yet is not green). A red night is named with its run's
  page and exits 1, whatever its commit: fix it, or quarantine its flaky test, and run it again by hand. Before
  `ios/Next/scripts/testflight.sh` the same check says whether the iPhone app's night passed.
- The pull request guard uses Ruff C901 to keep functions under `src/` at a complexity of 10 or less. Functions
  already over 10 can only get simpler; renaming or moving one does not carry its allowance. Run
  `uv run python .github/check_complexity.py --base origin/main` locally. When simplifying or deleting a listed
  function, lower its score or remove its entry from `scripts/complexity_baseline.tsv`. To see the current scores,
  add `--snapshot`; the guard refuses new entries and higher scores even if the snapshot contains them.
- Tests prefer real calls to mocks; unit tests cover pure functions. A scripted or fixture pass proves the harness, not
  a model: only `live` runs and the model evaluations of [Measuring the agent](operations.md#measuring-the-agent) do.
- A browser test makes what it needs, as the night's browser shards run it alone; one that saves a note sets
  `[memory] embed_enabled = false`, as no Ollama server runs there. One that waits on an async function of the page
  polls it with `page.evaluate`: `wait_for_function` takes the promise it returns for true at once (item 359).
- On your Mac, rustup's `cargo` goes first in `PATH`: Homebrew's ignores `desktop/src-tauri/rust-toolchain.toml`.

## Repeatable browser timing without a model

Run the ten-step browser timing fixture against its own scratch browser and loopback pages:

```bash
export DOT_HOME="$(mktemp -d)" DOT_LOG_DIR="$(mktemp -d)" DOT_CHROME_DIR="$(mktemp -d)"
DOT_SPEED_TASK_RUNS=30 uv run pytest -qs tests/smoke/test_chrome_speed.py::test_a_task_of_ten_steps_through_the_loop
```

The `SPEED task_latency` row reports the sample count, median, and nearest-rank 95th percentile for the daemon's
receipt of the first queued event and first successful browser result, and task completion. These start at submission to the run manager,
not at a UI paint. The first sample includes attaching to the already-running scratch browser; compare runs on the same
host and browser version. No model service, personal profile, or desktop interaction is used. A failed browser step or a result from the wrong page fails the fixture rather than contributing a fast-looking failed
run to the report.

## Timing real browser and Mac work

Item 3031's harness measures which step slows real browser and local Mac work. It is a fixed set of 30 tasks, each judged
by the end state it leaves and never by the run saying it is done: 20 browser tasks on local pages (what the page's
server received) and 10 local Mac tasks (a preferences file read back through `defaults export`, and a fixture window's
log). Each task is new work, the same work again, or the same goal on a page or window whose labels and layout changed.
A sample gets throwaway `DOT_HOME`, `DOT_LOG_DIR` and `DOT_CHROME_DIR` folders and a Chrome profile of its own, runs under
the owner's settings (yolo approvals), and leaves two times (to the first useful result, to the verified finish), the
wall time split into model wait, tool time and approval wait, and counts of turns, tokens, wrong targets, duplicate
actions and interventions. A run that fails stays in the results.

```bash
export DOT_HOME="$(mktemp -d)" DOT_LOG_DIR="$(mktemp -d)" DOT_CHROME_DIR="$(mktemp -d)"
# Offline: each task's reference plan, read page by page by a stand-in for the model. It proves the harness and every
# task's read-back, and measures what Dot spends around the model; it says nothing of a model.
DOT_PERF_OUT=/tmp/perf.jsonl DOT_PERF_RUNS=5 uv run pytest -qs --linux-smoke tests/smoke/test_perf_harness.py
# The measurement: the same tasks played by a model (the Mac tasks need macOS and DOT_DESKTOP_TESTS=1).
DOT_PERF_MODEL=anthropic:<model> DOT_PERF_RUNS=5 DOT_PERF_OUT=/tmp/perf-live.jsonl uv run pytest -qs tests/smoke/test_perf_harness.py
uv run python -m dotagent.evals.perf /tmp/perf.jsonl      # the table
```

`--linux-smoke` is for Linux only (it stands in for what macOS gives). `DOT_PERF_TASKS` picks tasks by id,
`DOT_PERF_PRICE` (`input,output,cached` dollars per million tokens) turns tokens into cost, and `DOT_PERF_LIMIT_S` cuts a
run. A 95th percentile is shown only for 20 or more runs. The harness's unit checks (`tests/unit/test_perf_harness.py`)
run in the gate: the task sets, each browser task's read-back against a real local server (right, wrong, missing and
doubled end states), and the counts and the table from events. The browser and Mac runs are `browser` and `desktop`
tests, so they run when asked and at night, not in the gate.

Releasing, and the commands that measure the agent: [Releasing and measuring the agent](operations.md).
