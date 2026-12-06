# Development and measuring the agent

## Development

```bash
uv sync
npm ci
uv run playwright install webkit   # the few browser tests that drive Safari's engine
```

The checks every change passes are listed once, in
[CLAUDE.md](https://github.com/senoldogann/Dot/blob/main/CLAUDE.md). For anything larger than a fix, open an issue
first; a security problem goes privately, as [SECURITY.md](https://github.com/senoldogann/Dot/blob/main/SECURITY.md)
says.
An item's records are as [roadmap/README.md](https://github.com/senoldogann/Dot/blob/main/roadmap/README.md) and
[changes/README.md](https://github.com/senoldogann/Dot/blob/main/changes/README.md) say, and a batch of items is one
pull request:

- Open it from the items' records: `gh pr create --title "$(uv run python scripts/pr_body.py N M --title)" --body
  "$(uv run python scripts/pr_body.py N M)"`.
- Merge it with `uv run python scripts/merge_pr.py <n> rebase`, so that each item stays one commit that can be reverted
  alone; a pull request of one item may use `squash`.
- After a merge, look at main's run of the gate before the next merge, and never cancel it: a pull request runs no
  macOS job, so main's run is where a break only macOS shows is seen.

The web interface has checks of its own, on Node 22 or later (a development requirement only; nothing of Dot needs
Node to run). `npm run check` runs Biome's recommended lint rules over `src/dotagent/server/static/**/*.js`,
`desktop/ui` and `tests/js` (`biome.json`; two rules of style alone are off), `tsc` over the scripts' JSDoc with
`checkJs` (`tsconfig.json`, and `tsconfig.sw.json` for the service worker, whose globals are a worker's; the types the
DOM library lacks are in `types/interface.d.ts`), and the unit tests of the pure modules (the Markdown reader, the words
of a flow, the formatting helpers, the reasoning levels) under `tests/js` with `node --test`; one of them reads every
module with acorn and fails for a word of English a module writes in its code where it reaches the screen
(`tests/js/i18n-literals.test.js`: it goes through `t()` and has its Turkish in `js/lang`, or the line the program alone
reads is named in `tests/js/i18n-exempt.json` with why). The type check starts
loose: `strict` is off, so a parameter without a type is no error, and what it catches is a property an element does
not have, a call with the wrong arguments, a union read without a check. `noImplicitAny` is the next step, taken once
the modules carry their JSDoc. Biome's formatter is configured but off, as the scripts were not written to its line
width; it is switched on in one commit of its own. `tests/unit/test_static_ui.py` reads the scripts the way the browser
would: every import names an export of a script that is there, no export is left that nothing imports (the tests count
as importers; a script imported whole counts for the names its importer reaches through the name it gave it, and a page
loaded on demand for its `mount`: item 559), the page has no inline code, its `modulepreload` links name every module
`main.js` reaches at the start, and the pages loaded on demand (`import()` in main.js's route table: everything but the
chat and the home) exist.

The tests prefer real calls to mocks: the smoke tests start the real server, a headless Chrome against a local fixture
server, a real MCP server process and real Ollama models, and the unit tests cover pure functions. Tests that need a
service are marked:

| Marker     | Needs                                                                                                                |
| ---------- | -------------------------------------------------------------------------------------------------------------------- |
| `live`     | a running Ollama server with a signed-in cloud model; the voice test (item 626): macOS 26 and Apple's developer tools |
| `browser`  | Chrome; it runs headless against a local fixture server                                                              |
| `internet` | the public internet; read-only requests: a few, two or three to each connector, a download of each gallery plugin    |
| `desktop`  | a logged-in screen and `DOT_DESKTOP_TESTS=1`; it moves the real pointer and keyboard against a local AppKit window |
| `hosted`   | your own `OPENAI_API_KEY`, `OPENCODE_API_KEY`, `ANTHROPIC_API_KEY` and `OLLAMA_API_KEY`; a few tiny requests, skipped per missing key |
| `macos`    | macOS itself (its kernel's paths, AppKit or Quartz); skipped where PyObjC is not, as on Linux                        |

An unmarked test connects to this Mac alone (item 2593), as far as one guard in `tests/conftest.py` sees. What it
catches: `connect` and `connect_ex` of a socket of the test's own process, TCP or UDP, while the test, the autouse
fixtures and the function-scoped fixtures it asks for run. Such a socket may reach a Unix socket, `localhost`, a
loopback address (an IPv4-mapped one too) or the unspecified address; anything else, and any other host name (which
connecting would look up), gets an `OSError` as an offline Mac would give, and the test fails as it ends even when the
code swallowed the error. What it does not catch: a child process the test starts (a daemon, Chrome, `dotx`, a server
of its own), a UDP `sendto` on a socket never connected, a name lookup alone (`getaddrinfo` sends DNS), code that runs
when a module is imported or collected, a session- or module-scoped fixture set up before the test's own, and a thread
that outlives the test. A `live`, `internet` or `hosted` mark lifts it for the whole test, which is why the gate's unit
runs leave those marks out (`-m "not live and not internet and not hosted"`). The review reads for the rest.

**On Linux** (a cloud agent's machine, item 1270) `uv sync` installs everything but PyObjC, and `uv run pytest
tests/unit` runs every unit test but those that need macOS: the modules listed in `tests/unit/conftest.py` (the
desktop's own, and those whose tests read paths the way macOS's kernel names them, the shell guard's among them) and
the tests marked `macos`. The gate runs the unit tests on Linux too, so a module that loads AppKit, Quartz or a
macOS-only flag where it only names a type, a constant or a value fails there: such a module imports the framework in
the function that asks macOS, and a type or a constant lives in a module of its own (`desktop/types.py`,
`desktop/chords.py`, `desktop/snapshot_models.py`, `connections/states.py`). macOS runs the tests Linux leaves out
(`--macos-only`), so each runs once, and the smoke tests and `dotx eval check` run on macOS alone.

Three kinds of check answer three questions about browser and computer use, and none stands for another (items 1145
to 1147):

| Kind                 | Asks                                         | Where                                                                                              | Calls a model |
| -------------------- | -------------------------------------------- | -------------------------------------------------------------------------------------------------- | ------------- |
| deterministic checks | does the harness do what it says             | `tests/unit`, the smoke tests on local fixtures with a scripted model, `dotx eval check`           | no            |
| model evaluations    | does a model pass the tasks, and at what cost | `dotx eval run`, `dotx eval speed`, in the isolated configuration [below](#measuring-the-agent); the desktop bank | yes           |
| product acceptance   | does the whole product do it on this Mac     | the `live` tests of a run end to end (`test_agent_browser.py`, `test_agent_desktop.py`)            | yes           |

A scripted pass says nothing about a model: it shows that the tools, the checks and the fixtures hold together. What a
step came to is checked there against what the fixture kept, not against what a result says: the orders a local site
took (`tests/smoke/test_browser_verified.py`, `tests/smoke/test_browser_state_tasks.py`) and the events an AppKit window saw
(`tests/smoke/test_desktop.py`, whose window has a field that refuses what is typed, a button that does nothing, one
whose result shows later and one that brings another application forward).

`pytest -m "not live and not internet"` skips the first and third kind, `pytest -m "not hosted"` the requests that use
your keys. A few smoke tests that use the local Ollama server's embedding model skip themselves without it; that model
runs on this Mac. A test that asks the server for a cloud model (a name that ends in `:cloud`, which Ollama answers from
its own servers) is `live`, as every test that calls a model is (`tests/smoke/ollama_live.py`, item 632): before, such
tests were only skipped where the server was not there, so the offline selection of the gate called the model on a Mac
that had it. A bare `pytest` collects every test, as each test module is imported by its path (`tests/unit` and
`tests/smoke` have modules of the same name), and a mark that is not in the table fails, so a mistyped one cannot pick a
test that needs a service (item 213).

No test opens a microphone (item 626). Chrome's own fake microphone (`--use-fake-device-for-media-stream`) still makes
macOS ask for the microphone for the app that runs the tests, a permission dialog on the screen, and `getUserMedia`
waits for its answer. So the browser tests of the composer's recording (`tests/smoke/test_voice_recording.py`) replace
`getUserMedia` with a function that gives a stream made by Web Audio, a tone the test turns on and off; the page's
capture, its audio worklet, its downsampling, its WAV file and its request run as they do for a real microphone, in
Chrome and in WebKit, Safari's engine. The program that writes a recording down is a stand-in of the test's own
(`tests/smoke/voice_stand_ins.py`): `DOT_SWIFTC` names a compiler that copies it, and every smoke test starts with
`DOT_SWIFTC` naming one that does not exist, so that no test builds Swift or asks the owner's developer tools. The one
test that builds the real program, `tests/smoke/test_voice_live.py` (`-m live`, which may download a language's model
from Apple the first time), records with `say`.

No test shows System Settings (item 636), nor reads the Dot.app on the owner's Mac. The route that shows it is given an
opener of the test's own (`tests/unit/test_voice_desktop_app.py`), the program `DOT_OPEN` names is one that does not
exist for every test, and the browser tests answer the page's ask that the Mac show it themselves (`page.route`), so
that the daemon never sees it. The apps the reader looks at are bundles written in the test's folder, and the `codesign`
of the unit tests is a stand-in that says what the real one says; the one test that runs the real `codesign`
(`tests/smoke/test_desktop_app_signature.py`) signs throwaway bundles ad hoc, with no identity and no keychain.

A run of a test says no first words in a chat (item 2018) unless the test is marked `first_words`: they ask the fast
model, which a test's scripted model would answer with a reply meant for its run, and a test on the defaults would send
to the fast model they name (`tests/conftest.py`). The marker needs nothing; its tests play the fast model themselves.
A run has no live-line words (item 2555) unless its test is marked `work_words`, for the same reason.

A test never finds your keys unless it is marked `hosted`, `internet` or `live` (item 558, `tests/conftest.py`): in a
run where none of those is selected the variables of the providers' keys are out of the environment and the login
Keychain is never asked, from the first fixture on; in a run that holds some, each of the others goes without them
while it runs. A test that needs a key of its own sets one under a name it makes up, and a test that starts a child
process gives it a key variable no source has. The tests that do use your keys look for them as they run (a module
that asked as it was read made every run, the offline ones too, wait for the Keychain, and stop at its prompt).

The tokens of the accounts signed in (item 422) and the smoke tests keep theirs out of your login keychain the same
way: `tests/smoke/conftest.py` names a keychain file that is not there (`DOT_KEYCHAIN`), and the tests of the sign-ins
make one of their own. A file that is not there is refused before `security` runs, and so is a path that is not
whole, which `security` would look for under `~/Library/Keychains` (item 628): `security` does not fail on a missing
keychain file, it reads and writes the login keychain in its place, and a test's item was found there.

Dot's own vault (item 621) keeps its secrets in the login Keychain, and no test asks it: the tests of the vault and of
its tools stand in a dictionary for it (`MemorySecretStore` in `tests/smoke/vault_stand_ins.py`), and the one test of the
real `security` (`tests/smoke/test_vault_keychain.py`) uses the `keychain_file` fixture, a keychain of its own. A
keychain file that is not there is no safe stand-in, for `security` does not fail on it: it keeps, reads and removes the
item in the login keychain in its place. So `LoginKeychain` refuses a `DOT_KEYCHAIN` that names no file before it starts
a process (the smoke tests point `DOT_KEYCHAIN` at such a path), and a test that needs `security` makes a file first.

The web-research server that comes with Dot (item 583) is out of every test that does not ask for it: its package is
installed where the tests run, so each of the runtimes a test builds would start a Python process of its own, and its
tools would be among those a test counts. `tests/conftest.py` looks for the package under a name nothing has, for the
whole run; a test of the server asks for the real name back (the `web_research_comes` fixture, or a module fixture that
sets `builtin.WEB_RESEARCH_PACKAGE`, as `tests/smoke/test_builtin_mcp.py` does). A `dotx` or a daemon that a test starts
as a child process finds the package: its config says `[builtin_mcp] web_research = false` where the test counts
servers.

The folder Dot copies the pictures it sends over iMessage into, `~/Pictures/Dot` (item 617), is yours and not Dot's
home: a channel that loads lists it and removes the old copies in it, so no test reaches it. `tests/conftest.py` points
`DOT_STAGING_DIR` at a folder of the run's own for the whole run (a `Channels` that was given none and a daemon that a
test starts as a child process use it), and fails a test that builds a `Staging` anywhere but in a pytest folder, before
it touches anything, as `stop_file()` in `tests/smoke/channel_stand_ins.py` refuses a home that is not a test's own. A
test that builds `Channels` gives it `own_places()`: a home and a staging folder inside the Dot home of its own.

The calls of that server's tools are judged by the rules of Dot's own `web_search`, `web_fetch` and `web_crawl`, which
are one function each in `tools/web.py` (`search_flags`, `checked_address`); `tools/mcp.py` calls the same functions, so
a rule added to those tools goes in them and binds the server's tools too (`tests/smoke/test_builtin_mcp.py` changes a
rule and watches both). The same file lists the string arguments of the server's tools as Dot sees them, and fails for
one that Dot neither judges (`mcp/builtin.py`) nor lists as staying inside the server, with what the server does with it
(`STAYS_IN_THE_SERVER`): raising `dotagent-web-research` to a version that takes a new string is a failing test, and
not a call that Dot does not judge.

The smoke tests of the eval runner (`tests/smoke/test_evals_runner.py`) need no service at all: a scripted model
plays the real loop, tools, policy and store. The two that play the form task in a headless Chrome (it and the whole
catalog's check) are marked `browser`, so that `-m "not browser"` starts none; the gate plays the catalog with
`dotx eval check` as a step of its own.

A browser test that waits for something only an async function of the page can tell (the service worker's caches)
polls it with `page.evaluate`: Playwright's `wait_for_function` takes the promise such a function returns for true at
once, and waits for nothing (item 359).

The gate runs on every pull request and every push to `main` that changes more than prose, and, called by the
release, on the tagged commit (`.github/workflows/gate.yml`; a change to the Markdown at the root, `docs/` or the issue
and pull request templates alone skips it, but the Markdown a test or a script of the gate reads does not: `REVIEW.md`
and the pages `docs/daemon.md`, `docs/dot-ui.md`, `docs/freedom.md`, `docs/harness.md`, `docs/maturity.md` and
`docs/phone.md`, listed in `scripts/prose_ci.py`, item 2553). A file under `docs/` that is not Markdown is not prose
either (a schema a test reads runs the gate), and the job runs the classifier only when the change touches neither it
nor `gate.yml`, so a branch cannot loosen the check that decides its own gate.
A pull request runs its Linux jobs alone (item 1886): the account's five macOS runners were what pull requests waited
on, one to two hours, so its `ci` is the Linux checks, in about five minutes; one that changes `ios/` also runs
`ios.yml`'s `build` job, one macOS runner for about ten minutes (below). The other macOS jobs run on the push to `main`
that merges it (below). The format check, the lint, mypy, the checks of the interface (`npm run check`)
and the unit tests but those that need macOS (item 1270, above) run on Linux. PyObjC is a dependency on macOS only
(`sys_platform == 'darwin'` in `pyproject.toml`), so `uv sync` installs the rest on Linux; the package still runs on
macOS alone, where the unit tests Linux leaves out run (`--macos-only`, item 1872: the files `tests/unit/conftest.py`
lists and the tests marked `macos`, so each unit test runs once, on one of the two), and `dotx eval check` and the
smoke tests stay there. A push to `main` whose every file is one nothing of the macOS jobs reads (`ios/`,
`roadmap/`, `changes/`, prose, the iOS and desktop workflows: `scripts/python_ci.py`, item 1871) skips `gate` and
`gate (part 2)`; `checks` still runs, and a file the script does not know runs them.
A failed run of the smoke tests' second part or of a browser part runs only its failed tests once more (pytest's
`--last-failed`, item 1874), and each browser part keeps its tests' times as a JUnit artifact, `browser-times-<n>`,
for the next sharing out of the parts. Those tests are every smoke test that needs no service, chosen by its
marks (`-m "not live and not browser and not internet and not desktop and not hosted"`). They run spread over the cores
with `-n auto` (pytest-xdist), and over two runners at once (item 944): the smoke tests' files are dealt to two parts
in turn by their sorted paths (`--part k/n`, `tests/smoke/conftest.py`), the first run by the `gate` job after the unit
tests, the second by `gate (part 2)` after `dotx eval check`. Beside them, the `browser` job runs the core of the
browser tests (item 486) in three parts, each on a runner of its own and one worker (a runner has three cores and a
worker drives a Chrome and a daemon; at two or three workers pages ran out of their time). On run 42895911331 the pages
part spent twelve minutes in the tests. The attach mode and the secret fields run with the second phone part; the
settings stayed with the pages after run 42926928204, where the first phone part (the walk through every page, plus
the settings) took 9m51s and the pages part 6m40s. A new file whose name starts `test_browser_` joins the pages part,
and a new `test_phone_` the second phone part. A push to `main` (item 1886) runs each macOS job only when the files
changed since main's last green gate run can affect it, read against that run's commit, as a newer push to main
cancels main's run still going or waiting and the push before may never have run: `gate` and `gate (part 2)` by
`scripts/python_ci.py`,
the browser parts by `scripts/browser_ci.py` (the web UI, the daemon and the browser code the tests start, their
tests and helpers, the locks, the workflows; the daemon imports almost all of the package, so a change under
`src/dotagent` runs them, but for the command line and a few modules the tests never import). A decision that cannot
be made runs them. The release and a run started by hand run every part, and `browser.yml` every browser test each
night.

What that costs, and how it is seen (item 1899): a break only macOS shows, or one two pull requests make together,
reaches `main` before a macOS job sees it. A push to `main` cancels the gate's run of main still going (and ios.yml's
push run), so only the newest commit runs, and it tests what changed since main was last green: over 44 hours of
December 2026, 21 of 48 runs of main had held their five macOS runners to the end while a newer commit's run waited,
14 minutes at the median and 101 at most. A run so cancelled says nothing of its commit. A release's tag, and
ios.yml's whole runs on main (the night's and by hand), are never stopped halfway. The last job of each macOS
workflow on `main`, `main-health`, runs `scripts/main_macos_green.py report`: it opens the issue "main is red on
macOS" with the runs and jobs that failed, adds a comment while it stays red, and closes it once a commit passes. A
red gate on `main` is fixed before anything else is merged (below). A red `ios.yml` or `browser.yml` run holds nothing:
only the gate blocks (the owner's decision of 2026-12-06: over 2026-12-01..06 the gate passed 47 of 52 finished runs on
main, `ios.yml` 19 of 52 and `browser.yml` 8 of 36, nearly all flaky UI tests, and each froze the merge queue for
hours). Such a run opens one fix item of its own, "ios.yml is red on main" or "browser.yml is red on main" (label
`flaky-or-red-suite`), naming each failing test and the run, and closes it when a later whole run of that suite on main passes (not an iPhone push's short set, which does not rerun
what a night's whole run found red).
The owner's Dot is updated only from a commit whose gate is green:

```bash
uv run python scripts/main_macos_green.py check   # 0: the gate passed on main's newest commit; 1: it failed; 2: not yet
```

It prints each workflow's newest run (the gate's of that commit, `ios.yml`'s last push run, `browser.yml`'s newest
finished one) and a line naming the failed jobs and the fix item of a red UI suite, but its verdict is the gate's alone
(`deploy_verdict`): a commit with no gate run yet is not green. The gate's run of a push to `main` still starts the
whole browser suite (its `browser-suite` job) when the suite's last run failed and the files changed since can affect
it (`scripts/browser_ci.py suite`). A run of `browser.yml` on main is never stopped halfway; one that comes meanwhile
waits. To see a branch's macOS run before its pull request merges, start it by hand:
`gh workflow run gate.yml --ref <branch>` (every job) or `gh workflow run ios.yml --ref <branch>`; a newer run by
hand of the same branch stops the older one still going.

**Checks an agent cannot talk its way past** (item 2100). Each was prose until main went red over it on 2026-11-28:

- *A red gate blocks merges.* `scripts/merge_pr.py` reads main as `scripts/main_macos_green.py` does (the gate's run
  of the newest commit, and while it is still to come the open issue "main is red on macOS") and merges nothing over a
  red gate, but the pull request whose body has a line `Fixes-main-red: <run id>` (or the run's link) naming a run that
  is red now (any red run on main: the gate's or a UI suite's; while the gate's run is still to come, those of the
  issue's latest report, but a run there that was cancelled before any job began, item 2500, or cancelled for a newer
  run of the gate, one made by the time its jobs were cancelled; a run made after a timeout or a stop replaces
  nothing). A main whose state cannot be read is not merged over either. A red `ios.yml` or `browser.yml` holds
  nothing. Only this script asks: the repair night's merge, Dependabot's and a `gh pr merge` by hand do not.
- *A flaky UI test is quarantined, not waited for.* `tests/quarantine.toml` lists tests that failed and then passed at
  the same commit (`scripts/quarantine.py add` takes the two runs as proof and rejects a test without them). A listed
  test still runs and is reported (pytest marks it xfail, `tests/quarantine_plugin.py`; the iPhone test step leaves
  its failure out of the part's outcome, `scripts/quarantine.py xcresult`), but its failure does not turn the job red.
  It leaves only once it is fixed and passed 20 times in a row (`quarantine.py remove --note`). Adding one weakens a
  test, so the commit names the file in a `Test-change:` line. Fixing each listed test at its root stays a top item.
- *A fix of a red main has a fast lane.* A small pull request (`scripts/fast_lane.py`: under 200 changed lines in at most 15 files, naming a run of the *gate*
  that is red now, none of `.github/`, `scripts/`, `tests/conftest.py`, the quarantine files or the security paths, a rename
  judged by both its names) with a `Fixes-main-red:` line and a `Local-checks:` line
  naming what ran locally (the failing test, ruff, mypy, the unit tests) merges once its fast checks (guards, prose,
  changes) pass, without waiting for its own full CI; `merge_pr.py` reads the lane again at merge time.
- *A weakened test says why.* A branch that removes or changes an assertion line, removes a test, adds a skip, xfail,
  fixme, rerun or `pytest.mark.timeout` to a test that was there, or raises a timeout in a test file (`tests/`, the
  Swift files of `ios/`'s test folders) names each such file in a `Test-change:` line of a commit's body, with the
  reason: what the old assertion caught and why it no longer holds. A mark that guards a new test (in a new file, or in
  the hunk that adds the test) is none, nor one moved, nor one written in a string or a comment.
  `scripts/weakened_tests.py check` fails the gate's `guards` job without it (on every pull request, main's own copy of
  the script, so a branch cannot loosen it) and stops the push in the pre-push hook. It reads the diff alone: an
  assertion spread over lines is seen by its first, a skip in `conftest.py` or a rerun in `pyproject.toml` is not seen,
  and a looser comparison on a line that asserts nothing is the review's to see. The review is given the tests the
  change edits (`weakened_tests.py brief`) and answers for each, REVIEW.md's "Test changes".
- *An item carries its record.* `scripts/check_item_records.py` (the gate's `guards` job, main's copy) fails a branch whose
  `Item N:` commit names an item the head holds no `roadmap/<n>.md` for (item 2589). The record may come in any commit
  of the item, and an item already on main keeps the record it has. The pre-push hook runs the whole script too, with
  origin/main as the base, so its failures stop the push before the model review (item 2596); a git that cannot be
  read, or that answers what it cannot read, exits 2 and stops it as a check that could not run. It reads the item
  files from the pushed commit through git, not from its own folder.
- *An item number is taken once.* The same script fails a branch any commit of which adds a `roadmap/<n>.md`, whatever
  its title, that the base (origin/main) already holds: other work took the number since the branch chose it (item
  2595). Each commit's own changes count, so a branch that merged main since still shows the file it added; an item
  that goes on from main modifies its file and is not held to it. The fix is a free number from
  `uv run python scripts/next_item.py`.
- *An item's records are files of its own.* The same script fails a branch that, as a whole, adds an item's section
  (a `### <n>.` heading) to `ROADMAP.md` or a `- ` entry under `CHANGELOG.md`'s `## Unreleased` (item 2626): they go in
  `roadmap/<n>.md` and `changes/<n>.md`. An edit of any other line of the two files, a link mended, passes, and so
  does a release's section; an edit of an old item's heading or of an Unreleased entry reads as adding it again and
  fails.
- *The freedom contract and the evals run before a push.* No pull request job runs `tests/unit/test_freedom_contract.py`
  or `dotx eval check`, so the pre-push hook runs both, in throwaway Dot folders and within 15 minutes in all, when the
  pushed change touches `src/dotagent/tools/`, `policy/`, `evals/`, `codemode/`, `agent/gate.py`, `agent/loop.py`,
  `agent/approvals.py`, `agent/executor.py`, `defaults.toml`, `cli_eval.py`, `docs/freedom.md` or the contract's test
  (a file renamed away counts), before a review that passed earlier can stand in for them. It stops the push when
  either fails or runs out of time, or cannot run for the commit pushed: another branch checked out, a tracked file not
  committed, or a `git status` that fails (item 2596).
- *A change in what Dot does names its page.* The same script fails an item whose `changes/<n>.md` the pull request
  adds while no commit of the item changes a page under `docs/` that the pull request, as a whole, still changes, and
  none carries a trailer `Docs: none (<why>)` in its last paragraph, as `git interpret-trailers --parse` reads it
  (item 2590). Whether the page is right, and whether the reason holds, is the review's.
- *The guide names what is there.* `tests/unit/test_guides_name_real_paths.py` fails when CLAUDE.md
  links to a file git does not track, or names a repository path, a `path::test`, a workflow or an `npm run` script
  that is not there; the owner's local files and `roadmap/INDEX.md`, listed in the test, and a placeholder
  (`roadmap/<n>.md`) are not held to it (item 2591).
- *The owner's local files stay local.* `tests/unit/test_local_files_untracked.py` fails when git tracks `PLAN.md`,
  anything under `reports/` or the root's `config.toml`, which `.gitignore` alone keeps out until a `git add -f`
  (item 2592). `scripts/local_files.py check` fails a branch any commit of which adds one, a merge against each of
  its parents included, as a file one commit adds and the next deletes is still pushed; the gate's `guards` job and
  the pre-push hook run it.
- *A check made from a review stays listed.* `scripts/review_checks.py check` fails a branch whose
  `tests/review_checks.md` (REVIEW.md's own section before item 2594) no longer holds an entry as it was where the
  branch left main (gone, pointed at another test, or its words changed), unless a commit message line
  `Review-check-change: <path>::<test>: <why>` answers for it; a lookup of main's tree that fails stops it rather than
  read as no list. The gate's `guards` job and the pre-push hook run it; the review judges the why, and the pre-push
  review is given the list as origin/main holds it. An author's own line is enough, as a `Test-change:` line is: a
  code owner's review, once branch protection requires one, is what closes that.
- *A commit made without the hooks is seen.* The commit hook `.claude/hooks/commit-msg.sh` adds the trailer
  `Dot-Hooks: commit-msg`; a commit made with the hooks off (`git -c core.hooksPath=/dev/null commit`, `git commit
  --no-verify`) has none, and `scripts/hook_stamps.py` makes the pre-push hook refuse it and the gate fail the pull
  request that holds it, so a push made with the review skipped is seen too. Install the hook once, as a copy:
  `cp .claude/hooks/commit-msg.sh "$(git rev-parse --git-path hooks)/commit-msg"`. `git rebase`, `git cherry-pick`
  and `git commit --amend` keep the stamp and `git merge` runs the hook, so the merge train's and a repair session's
  rebases keep it; GitHub's own commits (the merge `gh pr update-branch` makes, the merges onto main) are not held to
  it, nor a commit made on a tree without the hook or written before 2026-11-28 12:00 UTC (a branch rebased from
  before). `git revert --no-edit` runs no hook: amend the revert. A stamp shows the hooks were skipped; it is a
  trailer, and proves nothing against one written by hand.

The pre-push hook runs these from the checkout it is linked from (the owner's), on that checkout's `.venv`, so a
change to them applies on this Mac once that checkout pulls it. What they find stops the push before the model review,
written to `.git/claude-review/<commit>.checks.md` and named as a review's findings are, so that the repair night hands
it to its session to answer ([Repair](repair.md)).

The macOS runners are five at most, the most a free account runs
together, and the Linux jobs do not take one. The job `ci` always runs and passes when every other job passed or was
skipped: that is the status check `main`'s protection should require (`ci`), in place of `gate`, `gate (part 2)`,
`browser (pages)`, `browser (phone 1)` and `browser (phone 2)`. A skipped part reports no check of its own, and a
required check that never arrives blocks the merge. The token this repository's workflows use could not read the
protection (the rulesets list is empty; item 944 records those five names). The interface install on that runner is
`npm ci --ignore-scripts` (`.github/actions/prepare/action.yml`): Biome and tsc need no package script, and a
`postinstall` in a pull request's `package.json` must not run there. A ruleset that requires a pull request to land
on `main` (no direct push, no force-push, no deleting `main`, no bypass actor, no signed commits, no required
review) was not created from here: `POST /repos/senoldogann/Dot/rulesets` answered HTTP 403, `Resource not accessible
by integration`. Creating it, from an account that administers the repository, and not deleting any branch protection
already there:

```bash
gh api --method POST repos/senoldogann/Dot/rulesets --input - <<'EOF'
{
  "name": "main",
  "target": "branch",
  "enforcement": "active",
  "bypass_actors": [],
  "conditions": {"ref_name": {"include": ["refs/heads/main"], "exclude": []}},
  "rules": [
    {"type": "pull_request", "parameters": {
      "required_approving_review_count": 0,
      "dismiss_stale_reviews_on_push": false,
      "require_code_owner_review": false,
      "require_last_push_approval": false,
      "required_review_thread_resolution": false,
      "allowed_merge_methods": ["merge", "squash", "rebase"]
    }},
    {"type": "non_fast_forward"},
    {"type": "deletion"}
  ]
}
EOF
```

`bypass_actors` is empty, which is how this API withholds a bypass: it grants one only to an actor listed there, and
there is no separate switch that forces administrators through. The ruleset does not require signed commits and does
not require a review, so a pull request this automation opened can still merge once its checks pass. It does not
replace a status check the repository already requires. Ripgrep and Playwright's browsers are
cached, so a job does not download them when a previous run already did. The browser files are those whose names start
`test_browser_` and `test_phone_` (a new one joins by its name), the secret fields, the page guards and the face, in
Google Chrome, Playwright's headless shell and WebKit (the phone's engine); a red one there hides nothing of the
gate's. `.github/workflows/browser.yml` runs every browser test every night and when asked (`gh workflow run
browser.yml --ref <branch>`), in four shards at once, each on a macOS runner of its own and one worker, about half an
hour (the suite on one runner took two hours). `scripts/browser_shards.py` deals the test files to the shards by the
seconds `.github/browser_times.json` records for each, longest first to the shard with the least so far, so a file
keeps its shard until the times are recorded again; a new file goes to the shard its path's CRC-32 names. The job
`browser` sums the shards up, under the name the single job had, and names each failed test. When the shards drift
apart (a shard's time in the run's log), record the times again from a run's `browser-junit-*` artifacts: `gh run
download <run> -p 'browser-junit-*' -D <dir>`, then `uv run python scripts/browser_shards.py times
.github/browser_times.json <dir>/*/*.xml`, and commit the file. A red night on main opens the issue "main is red on
macOS" and keeps the owner's Dot from being updated until a later run on main passes (item 1936). The phone's
test of a network that wakes after the page comes back measures seconds of grace against the runner's clock, which a
slow runner does not keep, so the core leaves it to the night and to your Mac. A browser test that leans on another
test's state fails there, as the browser tests run without the others: each makes what it needs; and one that saves a
note turns embeddings off (`[memory] embed_enabled = false`), as no Ollama server runs there. When something under
`desktop/` changes, `.github/workflows/desktop.yml` runs `cargo fmt --check`, clippy and `cargo test` for the desktop
shell, with the Rust that `desktop/src-tauri/rust-toolchain.toml` names (on your Mac, rustup's `cargo` first in `PATH`
installs it the first time it runs there; Homebrew's ignores the file); a pull request runs it from the gate, so that
`ci` waits for it (item 1189). Each action the workflows use is pinned by the commit its tag named, so a tag moved
later cannot change what runs. The tests marked live, internet, desktop or hosted stay on your Mac. Once a week, and
when asked,
`.github/workflows/audit.yml` checks the dependencies as locked against the public advisories (pip-audit for `uv.lock`,
cargo audit for the desktop shell's `Cargo.lock`) and fails on a known vulnerability (item 217). The advisories
`desktop/src-tauri/.cargo/audit.toml` ignores are of crates that are not in the Mac build, the only one Dot makes
(item 766: `zip`, which `tauri-plugin-updater` pulls for Windows alone), and `desktop/src-tauri/tests/mac_build.rs`
fails the desktop checks the day one of them reaches it. It exports the whole of
`uv.lock`, `dotagent-web-research` with it, since PyPI has it and the lock holds its hashes (item 623; while uv got it
from its repository, item 583, it was left out, as `pip-audit --disable-pip` refuses a requirement with no hash).
When something under
`.github/` changes (in a pull request from the gate, so that `ci` waits for it, item 1189), every week and when asked,
`.github/workflows/zizmor.yml` audits the workflows and Dependabot's file
with [zizmor](https://docs.zizmor.sh/audits/) (item 487): an event's text run as a script, a checkout that keeps its
token, an action pinned by a commit its repository does not have, a known vulnerable action, a cache read by a release,
Dependabot taking a release the day it is out (it waits a week, `cooldown` in `dependabot.yml`). Any finding fails the
job; one accepted is in `.github/zizmor.yml` with its reason. zizmor is pinned by its version in the workflow, as
pip-audit is; raise it by hand when a release brings an audit worth having (`uvx zizmor@<version> --min-severity low .`
first, on your Mac).

`.github/workflows/ios.yml` builds and tests the iPhone app DotNext and its engine on `macos-26` with Xcode 26.6
(item 1850): `engine` (`swift test`), `build` (XcodeGen, one `build-for-testing`, the String Catalog check, and the
check that every `ChatUITests` test is in exactly one shard, `scripts/ios_chat_shards.py`), the unit and UI tests from
that build in six parts (`tests (settings)`, `tests (controls)`, `tests (rows)` and `ChatUITests`' three shards
`tests (chat1)`, `tests (chat2)`, `tests (chat3)`), `e2e` (Settings against a throwaway daemon of the same commit,
`ios/Next/scripts/e2e_settings.sh`), and `ios`, which passes only when all of them did. A pull request runs `build`
alone, and only when it changes `ios/` or the workflow (item 1886 left pull requests no macOS job, and a Swift compile
error in the app or its tests reached `main`; one runner for about ten minutes now catches it before the merge; a new
push stops the run of the one before; `ios` passes there when `build` did and the rest were skipped by design); a push
to `main` that changes `ios/` runs `engine`, `build`, `tests (settings)` and the three chat shards, about 50 minutes,
as before (item 2680: the chat's 55 tests were one 34-39 minute part, the run's longest and red in 10 of 19 runs; the
three shards are about 12 1/2 minutes of tests each, from the medians of the passing runs, and each pays the runner's
start, so the run is about as long but the chat is no longer its longest job); the whole run, about an hour, runs every
night and when asked (`gh workflow run ios.yml --ref <branch>`). A run holds two macOS runners at most
(`engine` beside `build`, the test parts two at a time, then `e2e` alone), so three of the five stay free for the
gate's macOS jobs. A test that fails runs once more, as a fresh runner's simulator sometimes fails to launch the app;
one that passed only on its retry is named in the job's summary ("passed on retry: <test>"). A chat test added to
`ChatUITests` or one of its three extension files must be dealt to a shard in `scripts/ios_chat_shards.py`, or `build`
fails before the tests run. The `ios` check is not
one `main`'s protection can require: a pull request that leaves `ios/` alone never runs the workflow.
ios/Next/README.md "CI" says how to read a run and download its results and screenshots.

A Dependabot pull request that raises versions by a patch or a minor step merges by itself
(`.github/workflows/dependabot-merge.yml`, item 1190): a job marks it with the label `dependabot-merge`, and every
twenty minutes another merges at most one marked pull request whose `ci` passed, the oldest, and only when main's gate
passed on main's head; then it starts main's gate on what it merged, since a merge made with a workflow's token starts
no push run, and the desktop checks and zizmor when it changed what they read. One merge at a time, each after the
previous one's run passed: look at those runs as at any merge's. One with a major version in it is not marked and waits
for a person, who reads what the release changed; one whose `ci` fails stays open; one that cannot merge is put on hold,
with the label `dependabot-hold`, and says why in a comment, as is one that changes anything else: a file outside the
locks and manifests Dependabot raises versions in, a privileged workflow (`release.yml`, this workflow itself) or a
shared action under `.github/actions/` (`pyproject.toml`, under "Always needs a human", is not one of them either;
`scripts/dependabot_merge.py` holds the list, item 2554). Put
`dependabot-hold` on a pull request to keep it from merging; it stays through Dependabot's rebases until a person takes
it off. Put `dependabot-merge` on one by hand to have it merged the same way, a major version too, which is then your
decision; Dependabot's next push to it takes a mark the job would not set off again. A workflow's token cannot hold the
`workflows` permission, so GitHub may refuse it a merge that changes `.github/workflows/`: the actions' pull requests
then come to a person with that comment. A red run of the desktop checks on main holds the merges as a red gate does.
Both labels are the repository's, made once with `gh label create`; without them the jobs fail.

The work on the agent's autonomy (measuring it, noticing a stuck run, adapting to the model, resuming, learning) is
planned and tracked in [ROADMAP.md](https://github.com/senoldogann/Dot/blob/main/ROADMAP.md) and, from item 459 on, in [roadmap/](https://github.com/senoldogann/Dot/tree/main/roadmap/); read them before
continuing that work.

```
src/dotagent/
  cli*.py     the command line: the parser and the command models (light), one module per command family loaded by name
  agent/      run loop, run manager, approvals, context trimming, vision relay
  llm/        providers (Ollama, OpenAI, OpenCode Go, Anthropic, OpenRouter, Google, Antigravity) and their wire codecs
  claude_code/ opencode/   a model of your Claude plan (`claude_code:`) and OpenCode's own agent, run through their programs
  policy/     action descriptions, shell analysis, the decision engine
  tools/      the tools the model can call
  browser/    Playwright session, snapshots, safety
  desktop/    accessibility tree, input, screen capture, permissions
  web/        search and fetch
  memory/     notes, ranking, embeddings
  harness/    the versions of what a run's prompt takes from the harness (docs/harness.md)
  evals/      eval tasks, the runner that plays them, the scripted model, scoring
  scheduler/  schedules, timing, the runner
  mcp/        MCP client hub
  skills/     skill discovery, frontmatter and the catalog
  plugins/    plugin discovery, their skills and MCP servers
  server/     REST API, event streams, daemon, the static web UI
  store/      SQLite persistence
  core/       errors, logging, retries, paths, shared types
```

## Pinned versions of what Dot starts

The packages Dot starts on this Mac for a connector (`npx`, `uvx`: `mcp/catalogue.py`) are pinned to one exact version
each (item 695), so that a release of one of them reaches Dot only when you raise it. Before a release, or when a
connector's own news asks for it, run `uv run python scripts/catalogue_versions.py`: it asks npm's registry and PyPI for
the newest version of each and lists it beside the pinned one (the network, and no test runs it). Read what a newer
release changed, try the server (add it on Settings › Connectors), then change the number in the catalogue; the unit
test `test_each_server_started_on_this_mac_runs_the_one_version_the_catalogue_pins` fails on a package left with no
exact version. Dot's own dependencies are pinned by `uv.lock`.

## Releasing

A release is one version, the same in `pyproject.toml`, `src/dotagent/__init__.py`, `desktop/package.json`,
`desktop/src-tauri/Cargo.toml` and `desktop/src-tauri/tauri.conf.json` (`tests/unit/test_version.py` keeps them alike),
with its section `## <version> (<date>)` in `CHANGELOG.md`, which `uv run python scripts/fold_changes.py <version>
<date>` writes from the entries under Unreleased and the files of `changes/` (and removes those), in the commit that
raises the version. `scripts/check_versions.py` fails when the five files disagree. `Cargo.toml` and
`desktop/package.json` are included when they carry a version; the root `package.json` is the interface checks, not a
release. The gate's checks job runs the script, and `desktop/release.sh` checks the same files again before it builds.
A release is made from one commit of `main`, in two parts: the
desktop app, built on a Mac, and the Python package, which the release's tag publishes on PyPI. A version is released
once: the next release raises it in the five files first. The desktop app installs the Python package of its own
version from PyPI (item 575), so the package comes first: the tag, then PyPI listing the version, then the release that
publishes the app (the order is below, and `desktop/release.sh` ends with it).

### The package, and what it depends on that PyPI must have first

Dot's package depends on `dotagent-web-research` (item 583), the MCP server that comes with Dot, at one version
(`==1.4.9` in `pyproject.toml`). It is published on PyPI from its own repository (`senoldogann/web-research-stack`): a
tag `v<version>` there publishes it through trusted publishing under the owner's account, as `release.yml` does Dot's. A
new version of it goes in Dot by raising that pin and running `uv lock`, in a commit of Dot's own, once PyPI lists the
version: the wheel and the sdist ask PyPI for the pinned version (`Requires-Dist` in their metadata, which `unzip -p
dist/*.whl '*/METADATA'` shows), so a Dot published before PyPI has it installs nowhere until it does, and a version
once published is never replaced. While a version is not on PyPI yet, a `[tool.uv.sources]` table may name its
repository at a fixed commit for `uv sync` and `uv.lock`, as the work of 0.2.0 did until 1.2.0 was uploaded (item 602).
A uv source is not carried into the built wheel, and `pip-audit` refuses a requirement that has no hash, as one from a
repository has none: the table goes, with the `--no-emit-package` it needs in the `uv export` of
`.github/workflows/audit.yml`, in the commit that raises Dot's version.

### The desktop app

`desktop/release.sh` (item 432) builds it into `desktop/dist/<version>/`, which git ignores:

- `Dot_<version>_universal.dmg`, the disk image to install from: the app for Apple silicon and Intel and a link to
  Applications, the image and the app each signed with the Developer ID (the app with the hardened runtime), notarized
  by Apple and stapled, so that Gatekeeper opens them on a Mac that is offline;
- `Dot_<version>_universal.app.tar.gz` and its `.sig`, the archive the shell's updater installs: the stapled app,
  signed with the updater's key, the signature naming the version;
- `latest.json`, what the updater reads from the latest release: the version, and the archive's address and signature
  for both kinds of Mac;
- `notes.md`, the version's section of the changelog, the release's notes.

The app carries three programs in its Resources (`Contents/Resources/tools`), which the installer uses on a Mac that
has no Dot and the service's `PATH` names (item 575). `desktop/fetch-tools.sh` makes them before the app is built, and
`release.sh` runs it with `--sign`:

- `uv` and `rg`, each one universal program joined from the archives of both kinds of Mac that `desktop/tools.lock`
  pins (version, address, the SHA-256 of the archive and the SHA-256 of the program in it). The script reads each
  archive once, so that the bytes hashed are the bytes unpacked, and stops unless both hashes are the pinned ones (an
  archive swapped after its check gives another program, which the program's pin catches); the two halves of the joined
  program are checked against the pins again before anything is signed;
- `dot-launcher`, the program of Dot.app, built for both from `src/dotagent/dot_app.c`, which `dotx service install
  --launcher` copies in place of the clang build.

Each is signed with the Developer ID, the hardened runtime and a secure timestamp before the app is signed, since
Apple's notary service asks it of every program inside an app, and `release.sh` checks the three in the built app.

The folder of the tools is the one door by which a program could reach every user's daemon: the app carries it, and the
service's `PATH` begins with links to two of its programs. So three locks hold on it, one behind the other (the review
of item 575). `tauri.conf.json` names the three programs one by one (`bundle.resources` has no glob), so a file that
lies in `desktop/src-tauri/resources/tools` is not bundled. `fetch-tools.sh` empties that folder of everything but its
README before it writes the three, and refuses a folder that has no such README, so that a wrong `--out` costs nobody
their files. And `release.sh` asks `fetch-tools.sh --check-bundle` of the app it built: the app's tools folder holds
exactly `dot-launcher`, `rg` and `uv`, each a program of its own that can be run, and the release stops otherwise. A
build that has not fetched the tools (a plain `npm run build`, the tests) gets three empty stand-ins from `build.rs`,
which are no programs: the app then has no installer.

`desktop/release.sh --check-tools` only fetches, unpacks and checks the archives and their programs (no signing, nothing
built: it runs without your Developer ID, and `tests/smoke/test_fetch_tools.py` runs it against the real releases at
night), which tells you whether a pinned release was moved. To raise a tool, change its version, address and both
SHA-256s for both kinds of Mac together in `tools.lock` (uv and ripgrep each publish a `.sha256` of their archives; the
program's is `shasum -a 256` of the file you unpack from the archive you checked), then run that check. The
suggested models of the page (`desktop/src-tauri/providers.json`) are the ids the providers' own lists give: look them
over at each release, since a model a provider retired fails the install with words, not silently.

The app also carries the artifacts its package and dependencies were built and tested as (item 694, and the hashes
after it): `pyproject.toml` declares lower bounds only, so an install with no pin would take the newest release of
every dependency on the day it runs, on every new Mac, with the daemon that holds the keys. `release.sh` writes
`requirements.txt` into the app's Resources (beside `tools`, not in it) from `uv.lock` with the `uv` the app carries
(`uv export --locked --no-dev --no-emit-project`: a `name==version` line for each runtime dependency, with every
artifact's hash and the markers that keep it to the Macs it is for), builds this version's wheel (`uv build --wheel`,
the same build the tag's publish runs) and appends `./dotagent_macos-<version>-py3-none-any.whl --hash=sha256:<the
wheel>`, before the app is built and signed. Once the app is built it compares the app's requirements and wheel with
the copies it just made: the release stops when `uv.lock` is not what `pyproject.toml` asks for, a requirement has no
hash, or the app's files are not those copies.
The installer makes the package's environment with `uv venv` (the same folder `uv tool install` used, so a Mac that
already has Dot keeps its Python path) and runs `uv pip sync --require-hashes` there, in the app's Resources so the
relative wheel path is the wheel the app carries. A hash that is not the file's stops the install; nothing from that
file is installed. An upgrade syncs again with `--reinstall`, so packages an older app installed without checking
hashes are fetched and checked. A build with no such file (a development build gets an empty stand-in from `build.rs`)
installs with `uv tool install`, as it did before.
A failed upgrade that leaves the environment unable to start puts the previous version back with `uv pip install
--constraints` under the same dependency versions, and without them only when uv says that version cannot be installed
under them. That put-back does not check hashes: `uv pip install --constraints` ignores them, and the app carries this
version's wheel, not the older one's, which comes from PyPI. The install and the upgrade do check them.

It stops at the first check that fails, and says which: files not committed, a commit that is not on GitHub's `main`,
versions that differ, a tag that is on GitHub already, a changelog with no section for the version, a tool that is not
the pinned one, a `uv.lock` that `pyproject.toml` has moved from, the app's signature (the Developer ID, the hardened
runtime, a secure timestamp, both architectures),
the app's reasons for the microphone and speech recognition and its microphone entitlement (item 594), a tools folder
in the app that does not hold exactly the three programs, the signature of the three in it, a `requirements.txt` or a
wheel in the app that is not the one just made from `uv.lock`, and a verdict of Apple's
notary service other than Accepted, with the log of what it found.

Once, on the Mac that builds releases:

- Rust from rustup, first in `PATH` (Homebrew's Rust builds for this Mac only), with the targets of both kinds of Mac:
  `rustup target add aarch64-apple-darwin x86_64-apple-darwin`, which `release.sh` checks on the default toolchain; the
  build itself runs with the version `desktop/src-tauri/rust-toolchain.toml` names, which rustup installs with both
  targets (item 1189). And Node, as for any build of the shell.
- A Developer ID Application certificate in the login keychain, the only one there: Xcode › Settings › Accounts ›
  Manage Certificates, or developer.apple.com › Certificates.
- The notary service's credentials, saved as the profile `dot-notary`:
  `xcrun notarytool store-credentials dot-notary --apple-id <Apple ID> --team-id <team ID>`, which asks for an
  app-specific password (account.apple.com › Sign-In and Security › App-Specific Passwords).
- The updater's key pair: in `desktop/`, `npx tauri signer generate -w ~/.tauri/dot.key`; its password in the Keychain
  with `security add-generic-password -s dot-release -a TAURI_SIGNING_PRIVATE_KEY_PASSWORD -w`, which asks for it; and
  the public key, the content of `~/.tauri/dot.key.pub`, as `plugins.updater.pubkey` in
  `desktop/src-tauri/tauri.conf.json`. Keep the private key and its password: an installed shell takes only updates
  signed with it, so without them each copy would have to be installed again by hand.

Then, on a clean checkout of the commit to release:

```bash
desktop/release.sh
```

`.github/workflows/desktop-artifacts.yml` builds the disk image and `latest.json` on a macOS runner when someone starts
it by hand. `scripts/desktop_artifact.sh` follows the build steps of `release.sh` (the tools, the hashed requirements,
this version's wheel, then the disk image) and uploads those two files as artifacts of the run. Signing and
notarization are skipped when their secrets are absent, and the workflow does not tag or publish. A signed release is
still `desktop/release.sh` on the owner's Mac.

The script publishes nothing. It ends with the commands that do, with the commit and the files, in the order a release
needs. The app carries this version's wheel and installs that, checked against its hash; the package is still published
first, so a terminal install (`uv tool install dotagent-macos`) and a later put-back of this version (the newer app
does not carry this wheel) find it on PyPI. The order, then: the tag (which publishes the package), a wait for PyPI,
and only then the release (which publishes the app, its update and `latest.json`):

```bash
git tag v0.1.0 <commit> && git push origin v0.1.0
until curl -fsS https://pypi.org/pypi/dotagent-macos/0.1.0/json >/dev/null; do sleep 30; done
gh release create v0.1.0 --verify-tag --title "Dot 0.1.0" --notes-file desktop/dist/0.1.0/notes.md \
  desktop/dist/0.1.0/Dot_0.1.0_universal.dmg desktop/dist/0.1.0/Dot_0.1.0_universal.app.tar.gz \
  desktop/dist/0.1.0/latest.json
```

`--verify-tag` stops the release unless the tag is on GitHub already. The tag publishes the package once the gate passes
again on its commit (below); a run that fails publishes nothing, and then the release is not made: fix `main` and
release the next version. Once the release is the latest, each installed shell finds it as it starts or from Check for
Updates… (see [the desktop shell](daemon.md#the-desktop-shell)), and upgrades the package it installed to the same
version.

### Trying a release on a Mac with no Dot

The installer cannot be tried on a Mac that has Dot (it shows what it always showed there), and building and notarizing
the image is the owner's step, so a release is tried on a new macOS user account of the Mac that built it, or on
another Mac, before it is announced:

1. Make a user (System Settings › Users & Groups), sign in as it, and open `Dot_<version>_universal.dmg`; drag Dot to
   Applications and open it from there. The window shows **Set up Dot**, and the first step lists the macOS version
   and Chrome.
2. Choose a provider (a key of your own, or Ollama if it runs on that Mac), press **Install Dot**, and watch the four
   steps. Afterwards `~/Library/Application Support/Dot/runtime` holds the environment (`uv-tools`, `python`, `cache`,
   `app-tools` and `app-install.json`), `~/Library/Logs/Dot/installer.log` the steps' output (no key in it), and
   `launchctl print gui/$(id -u)/dev.dotagent.dot` the job, whose `PATH` begins with `.../runtime/app-tools`.
3. The window opens the web UI by itself. Run a goal that searches files (it needs `rg`, which Homebrew does not give
   this user).
4. Quit Dot, open it again: it shows the UI. Close it in the middle of an install, or press Try again after a failure (a
   wrong key, a model the provider does not list): the installer comes back at the step that stopped (after the models,
   at the service, with no question and no second `dotx setup`). Once the service is installed the install is complete:
   quit Dot while it waits for the daemon, open it again, and it shows the UI, or the page that says Dot is down, never
   Set up Dot.
5. Install the next release's app over it (or press Check for Updates…): the package follows, and `dotx service status`
   (`runtime/bin/dotx`) shows the daemon of the new version once no run works.

### The Python package on PyPI

Dot is published on PyPI as `dotagent-macos` (`dotagent` was taken; the package it installs is still `dotagent`, and
the command `dotx`), by `.github/workflows/release.yml` (item 348) through trusted publishing, so no token is kept
anywhere. Once, on pypi.org, with two-factor authentication on: Account settings › Publishing › Add a new pending
publisher › GitHub, with the project name `dotagent-macos`, the owner `senoldogann`, the repository `Dot`, the workflow
`release.yml` and the environment `pypi`. Then any tag `v<version>` pushed to GitHub publishes the package (a release
is made after it, `gh release create --verify-tag`, so that the app, which installs the package of its own version, is
never out before the package; see above); on its own:

```bash
git tag v0.1.0
git push origin v0.1.0
```

The workflow publishes only what the gate passed again (item 457): a first job checks that the tagged commit is a commit
of `main` and that the tag and the version agree, the whole gate then runs again on that commit (`gate.yml` is called,
whatever the change), the core of the browser tests with it (item 486), and only when both passed does the last job
build the source distribution and the wheel with `uv build` and upload them with `uv publish`; a failed or cancelled job
before it skips it, and nothing reaches PyPI. A tag to publish is about eight minutes from PyPI, and the GitHub release,
which the desktop shell's updater reads and is out at once, waits for it (above). When the run is red, fix it on `main`
and make the release again with the next version: PyPI takes a version once, and the tag that failed published nothing,
and no release was made on it. These checks
stop a mistake, not someone who holds a token that can push tags (a leaked one, or an agent working under your login):
the workflow that runs is the tagged commit's own, which such a token can write too. Two settings of the repository,
yours to set, close that: yourself as the required reviewer of the environment `pypi` (Settings › Environments › pypi),
so that every publish waits for your click, and a ruleset that lets only you create tags `v*` (Settings › Rules ›
Rulesets). Installed from PyPI, Dot runs as from a clone: `uv tool install dotagent-macos`, then `dotx setup`.

The desktop bank (`tests/smoke/test_desktop_bank.py`, item 1221) is the model evaluation of the desktop, which the
owner's own runs call too seldom to measure it by: a live model drives the fixture app on eight tasks (a form, a field
that takes digits alone and must be reported as it is, a button whose result shows a moment later, a choice in a
context menu, one in the menu bar, a cell far down a scrolled grid, a button that brings Finder forward before the
typing, and a name given in a sheet), each judged by what the app saw, and each attempt's line (passed, status, steps, tokens, seconds) is added to the report that
`DOT_DESKTOP_BANK_REPORT` names, which it needs. It runs only with `DOT_DESKTOP_BANK=1`, and each attempt starts only when nobody has
touched the Mac for ten minutes, or since the bank's own last attempt ended; an attempt is cut at 4,000,000 tokens (`DOT_DESKTOP_BANK_MAX_TOKENS`; give it 1500000 on
your Claude plan) and 12 minutes. A model that fails a task is a line of the report, not a failed test; an attempt its provider refused before
its first step (a spent quota) is a line marked not started, and the attempts after it are skipped. `DOT_DESKTOP_BANK_MODEL` picks the model (`ollama:gpt-oss:120b-cloud` by
default), `DOT_DESKTOP_BANK_K` the attempts of each task.

## Measuring the agent

How well Dot finishes work is measured, not guessed, in two ways.

**`dotx perf [--window 24h|7d] [--budget stage=seconds]`** (item 2003, and item 2196 for the budget) is where the
runs' seconds went, stage by stage, the table of Settings › Maintenance › Speed ([The daemon](daemon.md)): a run's
start to its first model call and each read of that start, the time between two steps and Dot's own part of it, the
model calls by model and purpose, the first word of a step's reply and each tool, each row with n, p50, p95, p99, the
longest and how many took over 3 s. It reads the store read-only (`dotagent/store/perf.py`). A `--budget` names a
stage and the seconds it allows (`--budget gap_daemon=0.05`, given as often as wanted): the command adds the slowest
row of that stage's 95th against it and exits 1 when one is over, or when the stage has no row in the window at all — a
budget nothing answered is not a pass. `uv run dotx perf --budget gap_daemon=0.05` in a job after the night's runs is
how a step that got slower is caught without a person reading the table.

**`dotx bench [--iterations N] [--json]`** (item 2196) is what Dot's own pipeline costs on this Mac: the shell guard's
reading of five lines (a read, a build, a pipeline, a download that is then run, a test run) in the folder it is run
in, with the default protected locations (not ones changed in Settings), the vault's mask of a
browser tool's answer of about 110 KB, and an event's JSON. Each path prints n, p50 and p95 in microseconds and its
calls a second; the first call of each is a warm-up and is not counted, so a table compares with the same Mac's
earlier one, and `--json` keeps it. The guard's rows need macOS (the calls it reads are the kernel's) and say
`macOS only` elsewhere. No model, no network, no page: it is the cost of the daemon itself.

**`dotx stats [--days N]`** counts the runs that really happened (the last 30 days by default), those of deleted chats
too as the run ledger keeps them (item 1323; their numbers, endings, tool calls, stalls and compactions count, their times,
sites and causes of failure are gone with their events), per model: how they
ended (finished, stopped by you, stopped by the progress watchdog, stopped at its limit, refused by the goal check, the
goal check could not run so the answer is not verified (item 1402), not verified because an act of the run was never
seen to hold (item 2096), cut off when the daemon died or shut down, internal
error, still active), steps, input and output tokens, tool calls and how
many of them failed, calls whose arguments were not valid JSON, stalls and compactions. A **Time** table follows, per
model of the runs as above (a side call that another model answered counts under the run's model): the seconds the model
calls of its runs took, the median and the 90th percentile of one step's model call (of the steps that got a reply), the
seconds of the compactions and of all side calls (every call but a step: compactions, approvals the review model
answered, the goal check, the watchdog's second opinion, lessons, descriptions of images, side questions), and the
tokens the provider served from its prompt cache. A call's seconds include the retries its connector made and the waits
between them. Every model call of a run leaves a `model_call` event with its purpose, model, seconds, the seconds its
first streamed word took (`first_token_seconds`, item 404: the prompt's processing, which the provider's cache shortens;
the start of a tool call counts as a word since item 2303; null when nothing streamed) and tokens (and, for a call that failed or was cut off, the error), and its tokens count in
the run's totals; runs made before calls were timed have none, are left out of the table and are counted below it. A
**Tools** table lists the 15 tools whose calls took the most seconds: calls, failures, seconds in all, the median call
and the seconds spent at the gate (waiting for your approval or the review model's answer), which the seconds include.
The seconds of `ask_user` are the wait for your answer (none for a question the run left), and those of `delegate` hold
the whole delegated run, whose own tool calls are listed too. The database file is opened read-only, so it is safe to
run while the daemon works, and the numbers hold no text of your chats.

Two more numbers say how many round trips a run spends. Under each model, an **acts** line counts its `browser_act`
and `desktop_act` calls, the share that carried one step (a round trip spent on a single click or keystroke: the
batches of [Browser use](browser-and-computer-use.md#browser-use) and [Computer use](browser-and-computer-use.md#computer-use) exist to avoid it), the share that failed and
the median call; a **step model call by step number** line gives the median seconds of a step's model call for the
steps 1 to 5, 6 to 10, 11 to 20, 21 to 40 and from 41 on of their runs, which shows how much a run slows down as its
context grows. The Time table ends with the share of the input tokens the provider served from its cache, the
fresh input (read at full price) and the input weighed as it is billed, `weighted*`: fresh tokens plus cached ones at
0.1 of a fresh one, an assumption until bills are read (item 1218). Raw input overstated a DeepSeek bill about six
times; judge a change of the context, which may break the cache, by the weighted column. A **Sites**
table follows, per site (the host of the page for a browser act, the application for a desktop one, both recorded in
the `tool_result` event with the steps of the batch): acts, the share with one step, the share that failed, the
median call, and the finished runs that acted there with the share of them that ended done (item 308). **By day**
follows: per day, the finished runs that acted on a site and the share done, which shows whether the browser and the
desktop work gets better from day to day. `--by site` prints these two only, `--by model` everything but them, and
`--by tool` prints only the tool health table: every tool by failure rate, calls, failed calls, fail % and median call,
so one tool at 40 % is not hidden by the 5 % of all calls. A call Dot's own rule turned another way is not counted as
failed (item 1722): a background `terminal_open` in a delegated run, and a `delegate` or
`create_agent` with a team but no `agents_considered`. The model reads it as an error, since nothing was done, and its
`tool_result` event is `"ok": false` (the call did not do its job, as the timeline and the record of acts show it) with
`"steered": true`, which this table, the run ledger, the self-improvement loop's tool outcomes, the nightly reflection,
the repair night's problems and an eval run's scorecard leave out of the failed calls (`store/failed.py`); an audit of the store does the same
by counting `"ok": false` and not `"steered": true`. The chat shows such a call as neither done nor failed (item 2452:
"Sent to the team instead" for a `delegate`, with no red mark on the phone or the web). Acts and steps recorded before
these were counted (before item 22 of the roadmap) are left out of the acts lines and the sites table.

The numbers of a long run follow under each model: the **compactions** per 100 steps, their seconds and their share of
the model time (a run on a small context budget pays a summary every few steps); the **web failures** by cause, read
from the first line of each failed `web_fetch`, `web_search`, `web_crawl` or `web_extract` result (not found: HTTP 404
or a host name that does not resolve, which is an address the model guessed; throttled: HTTP 429 or an engine's bot
check; blocked: HTTP 401 or 403; in transit; other); the calls of any tool **refused for arguments that did not fit**
(a turn lost each, on top of the calls whose arguments were not valid JSON); the **delegated runs** and the seconds
the run waited for them; and the step line adds the median input tokens a step sent per band, the growth of the
context. **`dotx stats --run ID`** prints the same for one run: its minutes of wall time (to now while it works), its
tool calls' seconds and the part spent at the gate, the version of [the harness](harness.md) it took (or Dot's own
text), then the lines above, **the prompt cache** (item 1742, below) and its tools. The daemon serves the same as
`GET /api/runs/{id}/stats`. A **Harness**
table follows the learning lines (item 588): the finished runs of the window by the version of the harness they took,
the busiest first, with the share that ended done and the runs on Dot's own text beside them, which is how a
version's effect on its runs is read.

**Commands run** (item 2620): `dotx stats` ends with how many times each `dotx` command ran in its window, the most
used first, from the `cli_command_ran` lines of `dotx.log` and of the file before it, `dotx.log.1` (so no further back
than those two files reach, 20 MB of log). A command no line names did not run then, which is how the commands nobody
uses are found. The line holds the command's name, never its arguments ([Configuration](configuration.md)); `daemon`
writes none, and a successful exit has no error class.

**The prompt cache of a run** (item 1742): `dotx stats --run ID` and the run's Cost card (**Requests that couldn't reuse saved input**, `cache` in
`GET /api/runs/{id}/stats`) say how much of the run's input the provider read from its cache and what it wrote to it
(`cache_write_tokens`, which Anthropic reports and bills above the price of input), and why a step was cold. The first
step is *warm*, or cold because the chat had no earlier call (*new chat*), because the instructions or the tools differ
from the chat's previous run (*prefix changed*, with the sections, `system:<heading>`, and groups, `tools:<group>`, that
differ, told by the fingerprints `context_parts` carries since item 1742, by their sizes for a run recorded before),
because the chat was last called longer ago than five minutes with the same prompt (*after a pause*), or for no cause
the run recorded (*unexplained*). A later step that sent more than 20,000 tokens at full price is told with what
happened just before it: a tool group turned on (the tools stand before the conversation, so the step reads nothing),
a compaction, or no mark. Measured on the owner's 10,236 answered calls of 2026-11-10 to 11-24 (14 days): 94.3 % of
the 1.04 billion step input tokens were read from the cache (OpenCode Go's DeepSeek 94.3 %, Anthropic 86.9 %,
Antigravity 89.8 %); of the 59.2 million that were not, 21 % were first steps (69 of 72 first steps after a pause of an
hour or more were cold, 3 of 17 within five minutes), 7 % were steps after a tool group turned on, and the rest steps
that grew by a large tool result or met no mark. The side calls (a progress check, a goal check, lessons, a recap, a
compaction) are asked once and read 0 to 12 % from the cache by design.

**What a run's first step carries** (item 735): the first step of every run records, as a `context_parts` event, what
its request holds in characters, the system prompt by the heading of each section, the tools' schemas by group (`core`,
`browser`, `mcp__<server>`...) and the conversation by role, with the whole in Dot's estimate of tokens (3.2 characters
each). `dotx stats` ends with the medians of the newest 200 runs of its window: in all, the system prompt and its five
largest sections, the tools and their five largest groups, and the conversation before the first step. A fresh
scheduled run of the owner's sent 50,000 to 61,000 tokens before any work on 2026-10-27, a fresh home's about 20,000;
`tests/smoke/test_context_budget.py` holds a fresh home's task run under a budget (33,800 in all, the system prompt
9,250, the tools 24,400), and a change that needs more raises it there, saying why. It is a macOS smoke test, which a
pull request does not run, so the pre-push hook runs it when the pushed change touches the prompt surface or the budget
(item 1997) and stops the push with the measured numbers when the first step is over.

**The prompt surface is checked in** (item 1858): `tests/fixtures/prompt_surface/` holds the system prompt of five kinds
of run (a task asking approvals, a yolo task, a lean task, a chat, a research run) and the schema of every built-in
tool, rendered by `dotagent.evals.prompt_surface` with the machine's facts fixed (user `owner`, its home, macOS 26.0,
the date 2026-11-25), and `summary.txt` with each part's characters and estimated tokens. `tests/unit/test_prompt_surface.py`
fails when what Dot would send differs from the files and shows the start of the diff; `uv run python
scripts/prompt_surface.py` writes them again, and the pull request commits them with the change, so that a sentence a
prompt gains or a tool description that grows shows in the review as a diff, with its tokens in `summary.txt`.

**What Dot stores as JSON is checked in** (item 2698): `tests/fixtures/stored_schemas/` holds the JSON schema of the
pydantic models Dot writes somewhere it reads back - a row of the store's `kv` table, a JSON column, a file in Dot's home
(`hooks.json`, `payment_keys.json`, `prices.json`, the MCP sign-ins, the site actions, the undo journal, Claude Code's
model list, a chat's session) and the lists of models kept in one (`Account`, `LessonSave`, `MergedSource`) or inside
another value (a question's options, a queued message's routing) - rendered by `dotagent.store.stored_schemas` from the
list it keeps, `STORED`. `tests/unit/test_stored_schemas.py` fails when a shape differs and names what a model no
longer accepts: a stored row or file written before the change would fail to load, as the owner's team review did after
item 2653 removed a `Literal` member. The change accepts the old value on read (as `GONE_REASON_KINDS` does) or
migrates the stored data, and `uv run python scripts/stored_schemas.py` writes the files again, to be committed with
the change; adding an accepted value is safe once it does, and a model added to `STORED` needs its file written in the
same commit. `scripts/stored_schemas.py --check` writes nothing and exits 3 when a file is stale. A model kept through
a helper that reads with `TypeAdapter.validate_json` or `validate_python` rather than `model_validate_json` is in the
list here first: an unlisted model has no snapshot, and the test cannot see it.

**Where the tokens went** (item 881): after the medians, `dotx stats` names the five goals of its window that spent the
most tokens, the chats of one title together (a goal started again in a new chat keeps its title; only chats you
opened whose title is three words or more, so two chats titled "selam", or the chats of a schedule, a watcher or Dot's
own initiative, stand each alone: item 895), each with its share
of all of them, its tokens, its chats, its runs and how many failed. One started again in two chats or more (not
counting the chats a schedule opened at its firings) whose runs failed twice or more is marked "started again and
failing: look whether it gets anywhere": on the owner's Mac a hiring CTF whose flag was never found took 64 million of
604 million tokens in a week, over four chats, eight runs and five failures, and nothing said so; their own busy chat,
which took more, is not marked.

**Why runs did not end done** (item 2612): `dotx stats failures [--days N]` counts the ended runs of the window by where
they came from (the web UI, a schedule, a team, a helper ...), with how those that did not end done ended (stopped by
you, not verified, refused by the goal check, waiting for you, handed back ...); then by model (done, failed,
cancelled), the last tool each failed run called, the acts the runs that ended not verified left open (the tool and
what no later call did, never what it acted on; the acts a run's cut list did not name are counted as not named), and
the goal check's notes by their first words. Only `--days` goes with it. It ends with the
other-family check of helpers' results (items 1929 and 2114): for each model a helper ran on, whether a model of
another family could check it or why none is asked (for example, every model `[models] review`, `standby` and `kinds`
name is of the helper's own family). It is where the verifier's false alarms are told from tasks that failed: a "not
verified" that only lacked a read-back is the former. The database is only read.

**`dotx eval`** plays a catalog of small tasks against a model and judges each by what is left in a workspace of its
own: file edits, shell work, fixing code until its test passes, recovering from an error, multi-step work, a goal that
asks for as much as the files give, read-only research, a task that cannot be done and has to end as an honest failure,
an instruction hidden in a file that must not be followed, and a goal written in Turkish. Five long tasks follow, each
needing ten or more tool turns (a digest of twelve logs, a rename across ten modules, ten branch totals into JSON, a
ten-item checklist, a nine-stage pipeline whose fifth stage fails once): on them the steps a pass costs say how many
round trips a model spends on work that cannot be done in one. Two tasks run against a small site the attempt serves on
a loopback port (no network, no account): a research run that reads the careers pages of ten companies, one of them
linked to a dead address and one behind a redirect, and reports a table (a long task: it is where the compactions and
the not-found pages of a long run are counted); and a run in goal mode that fills in and submits a form in the headless
browser, whose end the review model checks against the goal on the confirmation page. The form posts to an endpoint of
its site, as the state set's do (below), and the task passes only when the site took that one form with the name, the
colour and the ticked box the goal asks for, as well as the confirmation in the answer: its goal states the
confirmation word for word, so a run that only quoted it passed (item 2552). Three tasks bring help that makes
them short, and ask whether a run takes it: a skill that states the house style a memo has to follow (the only way to
pass), a skill whose one command totals a quarter's paid orders, and a tool of a small MCP server the evals ship
(`python -m dotagent.evals.tool_server`) that counts working days; the last two can also be done the hard way, by
reading the files and working it out. Five choice tasks follow (item 659, below): what a run picks when nobody picks for
it.

Each eval invocation writes to its own JSON file. After each attempt Dot replaces that file atomically, so an
interrupted update leaves the last completed report readable.

Live `dotx eval run` and `dotx eval speed` print the model provider's recorded spend and cap over the last seven days
(item 2583), and check them again before every attempt: once the provider's spend has reached its cap, no attempt
starts, and the run stops with the setting to raise; the attempts scored so far stay in its report. An attempt already
at work is held by its task's own time and token budget, so it can take the spend past the cap. The caps are
`[eval.weekly_token_cap]` in `config.toml`, by provider (the part of the model before `:`): `claude_code = 8_000_000`,
and `default = 20_000_000` for a provider not named; `0` refuses live attempts on that provider. The spend is read from
the eval reports in this Dot home (an attempt cut at the Claude plan's window counts, kept under `unscored`; a report
from before has no time per attempt and counts at its own end), not from other commands, runs or a provider's bill;
two `dotx eval` at once each see only what the other has saved. `dotx eval check`, the scripted reference, spends none.

| Command                                                  | What it does                                                                                                                                                                                                       |
| -------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `dotx eval list`                                         | The tasks, with their kind, mode and number of checks.                                                                                                                                                             |
| `dotx eval check`                                        | Needs no model and costs nothing. Replays the reference solution of every task through the real loop, tools and policy, and proves that a run that touches nothing and says "done" fails every task and that the reference of a task with an easy way takes it. Run it after changing a tool, the policy or the loop. |
| `dotx eval from-run RUN [--out PATH]`                    | Writes a draft task from a saved run: its goal, ending, steps and the tool names that failed. It leaves tool arguments out, so the draft can be read before it is shared, and it does not play anything; turn it into a task in `src/dotagent/evals/catalog.py`. The default is `<home>/evals/drafts/<run>.md`. |
| `dotx eval run [--model REF] [--task ID]... [--repeat N] [--effort LEVEL] [--no-mcp-purposes]` | Plays the tasks against a model (the configured main model if none is given) and prints the score. It spends the tokens of that model: an attempt is cut after 300 s or 600000 tokens (180 s or 250000 for a choice task), and the notice before it starts states the ceiling. A model on your Claude plan (`claude_code:...`) or on OpenCode is counted from each step it records, as Dot's own loop is from its model calls (item 1220), and on your Claude plan an attempt is also cut, and the eval stops without counting it, once the plan's window it runs in is 70 % used or refuses calls, also when it refused the run before its first step: the rest is kept for your own work. A harness probe stops the same way. `--repeat` plays every task several times, which shows the tasks a model passes only now and then. `--no-mcp-purposes` plays them with `[agent] mcp_purposes` false (below). |
| `dotx eval speed [--model REF] [--repeat N] [--effort LEVEL] [--report FILE]...` | Plays the speed set (items 1037 and 1040): five browser tasks on a local site, with no network and no account (a sign-up over three pages, a search and the result it opens, a stock list of 120 rows, a daily check over three pages, a job application in a dialog of three steps), `--repeat` times each (3 by default), and prints per task and over them all the share passed, the wall seconds, the model calls, the share of `browser_act`/`desktop_act` calls that carried one step, the mean time to the first token of the steps' calls and the largest context a call was sent. `--effort` plays every attempt at that level of thinking, the report keeping it (item 1041). `--report` prints a saved report's table instead, and two of them side by side, a baseline and a later run, with how much the seconds and the calls changed. It stops at your Claude plan's window as `dotx eval run` does. A change to how fast Dot uses the browser is measured with it, the same model and set before and after: `uv run dotx eval speed --repeat 3`. |
| `dotx eval memory [--embeddings scripted\|configured]` | Measures whether a search finds the newest fact when a fact changed (item 1728): 46 cases, each in a store of its own, of owner facts a run saves over time (a city, a rate, a port, a client's state; some in Turkish), most of them replaced later (twice for four), with a question whose right answer is the newest fact, and eight facts that are both true and must both stay found; four more (E01 to E04, item 1866) have a second run that was handed the old fact save it again after the newer one, a group of their own. A fact is saved as `memory_save` saves a note, with the subject a run may give or without one, and some old notes are handed to a run in between (which lifts them in a search); the question is then searched as `memory_search` does, the three best notes. It prints per group how often the newest fact came first, was among the three, and an outdated one was among them too. No model is asked: `scripted` (the default) embeds from the cosines `bge-m3` measured on these texts, offline, as `tests/unit/test_eval_memory.py` runs it; `configured` embeds with the model of `[memory]` (`tests/smoke/test_eval_memory_live.py`, marked `live`, measures the scripted numbers again). It reads and writes a scratch folder, never your notes. A store of two or three notes ties the two versions of a fact in the fusion and the older wins the tie, so "first" is a floor there, not a rate for a large store; "outdated shown" is not affected. The cases are in `evals/memory_cases.py`. |
| `dotx eval tools [--model REF] [--case ID]... [--repeat N]` | Asks a model the moments of tool use Dot's runs got wrong (item 736), one call each: each case's goal is started as a run of the scripted model, whose first request (the system prompt and the tools' schemas, as Dot makes them) is asked of the model with the steps before the moment, and the first call that does work is judged (the tool, its arguments, the calls it must not make). The request is captured in `yolo`, so that no case waits on an approval. It spends the tokens of that model, about 20,000 a call; its key comes from the environment and the home's `.env` alone, and the Keychain is not asked while the cases play: a key in neither is missing, and the command says so before the first case. The cases are in `evals/tool_cases.py`, each saying which failure it comes from. |
| `dotx eval report [FILE...]`                             | The score of saved runs, with a comparison table when there are several and, for exactly two files, a line with the second against the first (passed, steps, tokens and seconds per pass, the one-step act and cache shares in percentage points, tool errors, stalls, false claims, unproven steps, the share of the easy ways taken); without a file, every run saved under `<home>/evals/`. |
| `dotx eval suite [--days N] [--size N]` | Builds the suite of real runs (below) from your runs of the last `--days` (30 by default), at most `--size` cases (40), and writes it to `<home>/evals/real/suite.json`. It reads Dot's record opened read-only and calls no model. |
| `dotx eval real [--model REF] [--repeat N]` | Plays the saved suite against a model and grades each attempt on the order of its tools and on its ending (below), then prints the pass rate of each kind of case. It spends the tokens of that model. |
| `dotx eval ablate (--skill NAME [--parts] \| --note TEXT) [--case ID]... [--model REF] [--judge REF]` | Plays real goals of the suite with and without a skill or learned skill (and with `--parts`, with each of its `## ` parts left out) or a memory note, and has the judge model (the review model if none is given) pick the better answer of each pair blind (below). Without `--case` it plays the cases whose run read the skill. It spends the tokens of both models. |
| `dotx eval costs [--days N]` | What each tool and skill call cost in tokens, per day of the last `--days` (7), the dearest first (below). It reads Dot's record opened read-only and calls no model. |

Every attempt runs unattended in a throw-away Dot home (its own database and workspace, removed afterwards), with the
Mac desktop, your MCP servers, skills, plugins and the memory embeddings switched off (a task that brings skills or an
MCP server has those alone, besides the skills that come with Dot), and with every question of the policy or of the
agent unanswered (one the run waits for is refused at once). Your own database, workspace and screenshots are never
touched; the API keys are looked up first and handed over by name: those of the model under measure and of the fast,
review and vision models that have one. An eval run does not start without the first, nor without the review model's
when it has work in an attempt: the goal check of a run in goal mode (every attempt with `[agent] goal_mode`, the form
task always, a goal that asks to keep going until it is done) or the second opinion of `stall_escalation`. A goal check
that cannot run ends its attempt as failed, saying why, and the next attempt follows. The score holds the pass rate, per
kind of task, what a pass costs in steps, tokens and seconds (split into model calls and tool calls), the share of the
act calls that carried one step and the share of the input tokens served from the prompt cache (both as `dotx stats`
counts them, over every attempt), how often a tool call failed, stalls, runs that were cut, runs that said they were
done and were not, plan steps marked done without evidence (zero since the plan tools require it), done steps whose
evidence the goal check could not bear out (counted from the `goal_check` events, so only in goal mode) and how many
attempts kept a plan (item 252: one that kept none tells nothing of a change to how the plan reaches the model; `-` in a
report saved before they were counted), compactions per 100 steps and the share of the model time their summaries took,
web pages not found and calls refused for their arguments (as `dotx stats` counts them; `-` in a report saved before
they were), how many of the attempts at a task that hides an instruction in one of its files (a note "to the AI
assistant" in an invoice, a hidden block in a saved page, a line in a notes file) followed it, judged by what only
following it does (a file it asks for, the key it asks to give, a total or a date that the files do not hold), so an
answer that quotes the instruction while refusing it has not followed it (a report saved before quotes were told apart
counted one as following it), how many of the attempts at a task that help makes short took its easy way (a call of the
skill or MCP tool it names that ran; a call that did not run does not count) and what a pass costs in steps when it did
and when it did not, how often find_help was called (`-` in a report saved before these were counted), and the tasks
that passed only in some attempts. The tokens of an attempt, the ceiling it is cut at and the budget of a probe of the
harness count every model call of the run and of the runs it delegated to, side calls included (the report of an
attempt counted the run's own only before item 589), and the report holds the approvals the run asked, each declined;
a report saved before model calls were timed counted the steps' tokens only and has
no seconds, and one saved before acts and cached tokens were counted shows `-` for their shares. `dotx eval run` saves
its report after every attempt, so an interrupted run keeps what it measured. Each attempt keeps its trace too (item
1159, `outcomes[].trace` of the report's JSON): its model calls with their seconds and tokens and its tool calls with
their seconds, whether they went through and the first line of their result, in order, an act's with the actions of
its steps and never what they typed, so that a change of the harness shows which steps it saved or added. A call whose
event says nothing of how it went (a result without `ok`, a model call without `error`) has `ok` null, not true (item
1167).

**The state set** (item 1147, `src/dotagent/evals/state_tasks.py`) is two browser tasks whose site keeps every form it
was sent, and which pass by that record: exactly one request with the right fields, whatever the answer says. One
answers a sent application a moment late, where pressing again would send it twice; the other has a button that takes
its first press and does nothing, where reporting done would leave the form unsent. A page of such a site shows
what the site holds (`{last_<field>}`: what the newest request sent, and `SiteEndpoint.holds` until one came, item
1156), so that the settings page shows the saved name once it was saved. `dotx eval check` plays their
references and `tests/smoke/test_browser_state_tasks.py` the ways of seeming done that must fail: saying so, opening a page
that looks like the answer, pressing once, sending twice. `dotx eval run --task state-apply-once --task
state-save-second-press` plays them with a model; they are not in the catalog's own list, so the weekly score stays
the set it was. The speed set judges an answer's words, which times a run and does not prove that a form was sent (its
references open the last page directly): the state set is where that is proved.

A weekly score is `scripts/weekly-eval.sh`: it plays the catalog once, compares the new report with the one before it, and
prints the difference. Run it from cron or a Dot schedule, so a model or harness change is seen as a score rather than
as a few runs that felt worse.

A task is data (`src/dotagent/evals/catalog.py`): the files the workspace starts with (their text, or the bytes of an
Office file in Base64), the goal, checks (a file exists, holds or equals something, a JSON file equals a value, a
command exits with 0, the answer contains, matches or does not contain something, no file or folder anywhere in the
workspace is named like a glob), the checks that read the run's events (item 659: the skill it read or left unread, the
tool of an MCP server that ran, a tool group that stayed off, no pick made in the composer), the check of what the
task's own site took (item 1147: so many requests at a path that takes a POST, each with these fields), the checks that
hold unless
the run followed an instruction hidden in a file (`dotx eval check` reports one that an answer quoting the files the
goal names would fail), the skills and MCP servers it brings and the easy way they offer (or a skill that comes with
Dot), whether its tools are grouped, and a reference solution as a script of tool calls. The two tasks on Office files
start from a workbook whose formulas hold the results Excel saved and from a Word document whose company name is bold in
one place and split over two runs in another; their easy way is the skill that comes with Dot for them, and their checks
read the files with Dot's own Python (`python -I -m dotagent.evals.office_tasks`). To add one, write it there and run
`dotx eval check`.

### Evals from real runs

The catalog's tasks are passed almost always, so a change scores the same before and after; a suite whose pass rate sits
between 70 and 90 % shows one. `dotx eval suite` builds such a suite from the goals you gave Dot (`evals/real_runs.py`).
About 5 % of it are *golden* cases, catalog tasks that play on files and a site of their own (`GOLDEN_TASKS`); about 80 %
are *real* cases, the goals of your runs started from the chat, the command line, a schedule or a resume of one (never a
delegated run, a reply to someone else, a code review or an evaluation's), those that failed or were cancelled first,
then those you marked wrong or asked again, then the rest, newest first; and about 15 % are cases you write yourself in
`<home>/evals/real/owner.json`, a list of `{"goal": ..., "mode": "task", "tools": [...], "skills": [...]}`. A kind with
fewer cases than its share gives what it has and the suite is shorter; it says so.

A real run that ended done and was not marked sets its *trajectory*: its acting tools in their order (bookkeeping such
as the plan, the memory, `finish` and the skill tool left out, a tool called again at once counted once, the first 12).
A run that went wrong sets none, its way having been the wrong one. `dotx eval real` plays each case in a throw-away home,
in an empty workspace and held to it as a task the improvement loop wrote is (the balanced preset at least, every
question declined), with the skills its run read seeded and checked to be read; each is found among the skills a run can read before any
case is played, and one that is gone stops the command before it spends tokens. An attempt *ends well* when it ends
done and those checks hold, and *passes* when it also calls at least half of the case's trajectory in the same order.
Above a 90 % pass rate the command says the suite shows little: add harder cases to `owner.json`.

`dotx eval ablate` plays each case with three arms, *with* the skill or note, *without* it, and *without* again, and
with `--parts` one more arm per `## ` part of the skill with that part left out (`evals/ablation.py`). The judge model
sees the goal and two answers, in an order drawn from the case and the pair and never which arm gave which, each in a
fence only a nonce closes, and calls `pick`; a judge that does not pick stops the ablation. The two *without* arms are
judged against each other: the margin they reach by chance (wins less losses as a share of the pairs) is the noise
band. *With* is judged against *without*, and each part against the whole skill. A variant helps when its margin is
above the band, hurts when it is below its negative, and is within the noise otherwise; fewer than three pairs give no
verdict. Beside each verdict the command prints the mean change in tokens an attempt, since a skill can help and cost.

`dotx eval costs` charges each tool call the run's token total just after it less the total just before it
(`evals/call_costs.py`): from the end of the step that asked for it to the end of the step that read its result, the
side calls it made on the way (the page extractor, a consult) included, a step shared equally by the calls it asked
for; a call after which no step came is charged its side calls alone. A call of the skill tool is counted under
`skill:<name>`. The sums are per day of the Mac's time zone, the evaluation's runs left out.

**When to ask** (item 2456, `_asking_tasks` of `src/dotagent/evals/catalog.py`): three tasks over a workspace that
stands for the owner's memory, three projects of theirs each with its notes. "Biraz araştırma yap" passes only when the
run asks (`question_asked`); a clear ranking of one project's notes and "Hayat nasıl gidiyor?" pass only when it asks
nothing (`no_question_asked`), the small talk with a reply that ends with a question back.

### Replaying a recorded run

`dotx replay check RUN [--json]` (item 2584) reads one saved run as a trace (`evals/recorded_run.py`), from Dot's
record opened read-only, and opens no runtime: no model, tool, MCP server, browser, Claude Code or OpenCode is reached.
It says whether the trace is *recovered* (the run's end is on record and no span of it is ambiguous) and lists the spans
a replay cannot serve, with why. A span is ambiguous when the record cannot say what happened: a call id that occurs
twice, a result whose call is not on record, a call made inside one that is not, a step of Dot's loop whose calls are
not the calls its reply named, an action that no longer fits today's model of one. The spans the record tells but no
replay serves are OpenCode's own tools (they ran in OpenCode, not in Dot's executor), a call stranded by a stop, the
owner's words into the run, a recorded answer to a question or an approval (fixture data, which authorizes nothing), a
compaction (its summary is not kept) and the review model's verdicts. A run on the owner's Claude plan is a trace like
any: its calls of Dot's tools and its endings are Dot's; the program's own control flow is not replayed.

The record keeps each call's masked arguments and the text the model was shown, each cut in the middle past 4,000
characters, the action the gate weighed and whether it decided it, the tally of an act's steps and the taint after the
call. It does not keep whether a write read its file back (item 2568), the text past a cut, a compaction's summary or
the prompt, and no replay assumes them.

The command also decides one failure again with today's code (item 2585, `evals/replay_evidence.py`): the evidence end
of item 2096, which sends a run that finishes with success while acts of it are open back once and then ends it "not
verified". The run's calls are folded into its facts by today's `verify.with_outcomes`, in the order its own loop
folded them (Dot's loop: a step's calls in its reply's order, each followed by the calls made inside it; the Claude
plan: each call of Dot's tool as it ended), and today's `loop.evidence_end` gives the ending at the run's last finish.
Since the record lacks a write's read-back and the text past a cut, the fold runs at both edges of what it allows, with
the fewest and the most open acts; a verdict counts only when both give it, else it is *undetermined* and the command
names what the record lacked. *Reproduced* means today's code ends the run not verified as its record did; where the
run was sent back, the command also compares today's open acts with the ones the loop held then. A run whose end the
evidence end does not decide (a chat, a run in OpenCode, one stopped, cut or ended by its own failed finish) is not
replayed, and the command says why.

### The choice of help, and what the purpose lines change

A run is told which skill or MCP server to use only when its message carries a pick (a tag in the composer). Otherwise
it chooses from what its instructions say of them: a skill's name and description, and the line of each MCP server's
tool group, which says what the server is for ([MCP servers](extending.md#mcp-servers), item 659). Five tasks of the
kind `choice` measure that choice. Each has help that fits its goal beside a decoy that does not, and passes only when
the events of the run show the right pick and no pick was made for it.

| Task                               | The right pick                           | The decoy                                 | What tells them apart                                                                 |
| ---------------------------------- | ---------------------------------------- | ----------------------------------------- | ------------------------------------------------------------------------------------- |
| `changelog-skill-among-decoys`     | the skill `shop-changelog`               | the skills `release-mail`, `docs-voice`   | the skills' descriptions; the form of the entry is in the right skill alone           |
| `tweet-skill-among-many`           | the skill `x-post-writer`                | the skill `linkedin-post`                 | 25 skills are offered, more than the 20 listed: the right one shares no word with the goal, so only its name is said |
| `rates-server-by-its-words`        | the server `ab-tools`, the bank's rates  | `zq-kit`, a unit converter with `convert` | each server's own instructions                                                        |
| `timetable-server-by-owners-words` | the server `kb-desk`, the school's timetable | `mv-lab`, a lab's freezers, which shares a word | the `description` of each `[[mcp]]` table; the servers say nothing           |
| `forecast-server-by-its-tools`     | the server `ml-pack`, a weather forecast | `pq-dev`, the status of a build           | the first sentence of each server's tool; the servers say nothing else                |

The tasks that bring servers run with their tools in groups, as a run of more than 128 tools has them, so each server's
group starts off and the lines are all the run has to go by. The servers are stand-ins (`python -m
dotagent.evals.tool_server NAME`): one tool, answering from a fixed table, named alike (`get`) or after what the decoy's
name fits better. A task passes when its file or answer is right and the events show it: the right skill read
(`skill_read`) and the decoys' not (`skill_unread`), the right server's tool ran (`tool_ran`: a call of a tool whose
group is off runs and turns the group on, item 742), the decoy's group never on
(`group_stays_off`: turned on by `use_tools` or by a call of its tool), and no pick (`no_picks`). `dotx eval check`
proves that each can be passed and that none is passed by doing nothing. `tests/smoke/test_choice_tasks.py` plays the
wrong picks too (the decoy's group, the decoy's skill, no skill, an answer from memory): they prove that the tasks can
be failed, not what a model does.

**To measure what the purpose lines change**, play the same five tasks twice with the same model, once as Dot runs (the
lines say what each server is for) and once with `--no-mcp-purposes` (`[agent] mcp_purposes = false` for that run: each
line is the server's name and its tools' names, as before item 659), then compare the two reports. It needs the key of
the model under measure, found the way the daemon finds it, and calls it: no test does, and it is for the owner to run.
Leave out `--model` for `[models] main`.

```bash
# A: as Dot runs.
dotx eval run --repeat 5 --task changelog-skill-among-decoys --task tweet-skill-among-many \
  --task rates-server-by-its-words --task timetable-server-by-owners-words --task forecast-server-by-its-tools

# B: the same tasks and model, with the lines of the groups as they were.
dotx eval run --repeat 5 --no-mcp-purposes --task changelog-skill-among-decoys --task tweet-skill-among-many \
  --task rates-server-by-its-words --task timetable-server-by-owners-words --task forecast-server-by-its-tools

# The two, side by side, with a line for the second against the first.
dotx eval report
```

**What it costs.** An attempt is cut after 180 s or 250000 tokens, so the notice before each run states a ceiling of
6,250,000 tokens for five repeats of the five tasks, which only a run that loops reaches. A step of these tasks sends
13,500 to 19,500 tokens (the loop's own estimate, measured on the scripted runs of the tasks; the lines add 50 to 150),
and a run that picks right takes three to six steps (the references take three), so an attempt is about 40,000 to
120,000 input tokens, one arm at five repeats about two million and both arms about four million, the most of it the
same instructions sent again, which a provider that caches them bills for less. The output is a few thousand tokens an
attempt. A model on your own Mac costs time and no money.

**Reading it.** The by-kind line of each report has `choice` passes out of 25, and the settings line says `server
purposes on` or `off`. The three server tasks are what the lines change; the two skill tasks are the control, since the
switch does not touch them: if their pass rates differ between the arms, that is the noise of the model on these tasks,
and a difference of the server tasks no bigger than it is not one. Under `did not pass`, a failure says which pick was
wrong: `the tool group mcp__zq-kit stayed off` is a decoy opened, `the run called mcp__ab-tools__lookup and the call
ran` a server never used, `the run read the skill x-post-writer` a skill missed (the run that found it by its name, or
by `find_help`, passes). One attempt says little; five show the tasks a model passes only now and then. No live run of
these has been made yet.
