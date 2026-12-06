# Development

```bash
uv sync
npm ci
uv run playwright install webkit   # the few browser tests that drive Safari's engine
scripts/check.sh                   # the gate's checks that run on this machine
```

A guard that fails says what to do; its message is the rule. What no check holds:

- A batch of items is one pull request, opened from the items' records: `gh pr create --title "$(uv run python
  scripts/pr_body.py N M --title)" --body "$(uv run python scripts/pr_body.py N M)"`.
- Merge only with `uv run python scripts/merge_pr.py <n> rebase` (`squash` for one item): it alone refuses a red gate.
  Only the gate (`ci`) blocks a merge (the owner's decision of 2026-12-06): a red `ios.yml` or `browser.yml` run on main
  opens a fix item "<workflow> is red on main" and holds nothing. A flaky UI test that failed and then passed at the
  same commit goes on `tests/quarantine.toml` (`scripts/quarantine.py add` takes the two runs as proof): it still runs
  and is reported, its failure does not turn the job red, and it leaves after 20 passes in a row; fixing it at its root
  stays a top item. A small `Fixes-main-red:` pull request with a `Local-checks:` line merges without its own full CI
  (`scripts/fast_lane.py` says when). After a merge, look at main's run of the gate before the next one, and never
  cancel it: a pull request runs the browser and iPhone parts its files can affect (the owner's decision of 2026-12-06)
  and, on Linux, the portable offline smoke tests (item 2703), but no macOS job for the unit and the other smoke tests.
  Main's run waits six minutes on Linux before it asks for a macOS runner, so a newer push replaces it (item 2714), and
  it runs the Linux smoke shards on the merged tip, the unit tests and the smoke tests that need macOS. Main's `ios.yml`
  run builds only: the iPhone's tests ran in the pull request and run again in the night's run, so before
  `ios/Next/scripts/testflight.sh` look that the night's (or a manual) `ios.yml` run of the commit passed. The night's
  `smoke-macos.yml` runs all the offline smoke tests on macOS, and that is where a break only macOS shows in a portable
  one is seen (its red run opens the fix item "smoke-macos is red on main", its green run closes it). In a burst of
  merges less than six minutes apart no run reaches macOS until the burst ends: a deploy waits for it. To see a branch's
  macOS run before it merges: `gh workflow run gate.yml --ref <branch>`.
- The owner's Dot is updated only from a green main: `uv run python scripts/main_macos_green.py check` exits 0.
- Tests prefer real calls to mocks; unit tests cover pure functions. A scripted or fixture pass proves the harness, not
  a model: only `live` runs and the model evaluations of [Measuring the agent](operations.md#measuring-the-agent) do.
- A browser test makes what it needs, as the browser jobs run it alone; one that saves a note sets
  `[memory] embed_enabled = false`, as no Ollama server runs there. One that waits on an async function of the page
  polls it with `page.evaluate`: `wait_for_function` takes the promise it returns for true at once (item 359).
- On your Mac, rustup's `cargo` goes first in `PATH`: Homebrew's ignores `desktop/src-tauri/rust-toolchain.toml`.

Releasing, and the commands that measure the agent: [Releasing and measuring the agent](operations.md).
