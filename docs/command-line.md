# The command line

`dotx setup` checks this Mac, asks for the model Dot runs on and stores its key, and installs the service (see
[Install](overview.md#install)); `dotx --help` lists every command, and `dotx COMMAND --help` its flags. The model it
asks for is also the fast and review model (and the vision model when it sees images), except a model that answers only as
its own agent (one of Zen's free models through OpenCode, or Claude Code's on your plan), which is the main model alone. With the models of a provider other than
Ollama it asks the Ollama of this Mac for `bge-m3`, and where there is none it writes `[memory] embed_enabled = false`
(the notes are found by their words alone, as `dotx doctor` then expects) and says how to switch it back on.

`dotx doctor` checks the home directory, ripgrep, Chrome (with a throwaway start of it), whether the sandbox of code mode
starts Python and holds (item 1503: its row `code mode`, which `code_run` goes by: where it fails, no code runs), the macOS version and the
permissions the desktop tools need, the Office applications and the OneDrive folders of the skills that come with Dot
(none is opened), the commands and secrets of the configured MCP servers (none is started), Ollama, the keys of OpenAI,
OpenCode Go, Anthropic, OpenRouter and Google (OpenRouter's row says what its key has spent), the login of a Google
Antigravity account, the embedding model and the configured models, each of which its provider must serve to the key
(Ollama and Anthropic answer for the model itself, OpenAI, OpenCode Go, OpenRouter and Google through the list of the
models they serve), and says how to fix what is missing. `dotx health` prints the health report of the last 24 hours
that Dot keeps for you each night (item 2486, [The daemon](daemon.md), "Health in use"); it reads the database and the
log only.
It warns, without failing, when the review model is also the main model,
when an MCP server's command or secret is missing (Dot starts without that server's tools), when a single tool of a
connected server was left out because its schema cannot be used (item 1001: `dotx doctor` starts no server, so it asks
the running daemon, once it has proven that it holds the token, and prints a row per tool with why; with no daemon
running it tells none, and a daemon that cannot be asked is a warn row of its own with why and its fix; Settings ›
System's checks and the service's page name them too), and when a provider's list
of models could not be read or the Ollama server could not be reached, as the provider's own row says why (the models of
an Ollama server out of reach are not asked, so the doctor does not wait out the retries of each). It shows too where
each program Dot keeps up to date stands (Claude Code, OpenCode, Firecrawl Local) and which pinned packages have a newer
release, from the daemon's last check, warning when a check or an update failed; `dotx updates` makes that check now,
asking the registries, and installs nothing ([Programs kept up to date](daemon.md#programs-kept-up-to-date), item
2488). The examples below write `dotx`: run it as `uv run dotx`, or put `.venv/bin` on your `PATH`.

```bash
dotx run "Find the opening hours of the Helsinki Central Library and save them to hours.md"
dotx run --mode research "Compare the free tiers of three hosted Postgres services"
dotx chat
```

`run` carries out one goal and prints the result; `chat` keeps a conversation going (`/new` starts a fresh one, `/exit`
leaves).

While the daemon of this Dot home runs, `run` hands its run to it (item 1203): the daemon starts the run, with the
source that a run of the command has (`cli`, `review` with `--review`), in its own Chrome, a tab beside its chats'
(Dot's Chrome profile is one process's at a time, so a run of the command's own process waited on the daemon's browser
work, and theirs on it), and its screen is on the pages as any run's is, the phone's too. The command follows it over
the daemon's API (the address of `[server]` and the token in the Dot home, once the daemon has proven that it holds it)
and prints what it prints for a run of its own: the steps, the answer, what the run needs from you, the questions it
left. The lessons of the run are drawn by the daemon after its end: the
run's page shows them. With no daemon of the home (it never started there, or nothing listens at its address), the run
works in the command's own process, as on a Mac without one; a program or a daemon of another Dot home at the address is
said, and sent nothing. `dotx resume` and `dotx chat` work in their own process whether or not a daemon runs.

Approval summaries and run events show terminal controls as literal escapes such as `\x1b` and direction controls as
code points such as `<U+202E>`. Dot preserves tabs and line breaks, including CRLF across streamed chunks, and applies
its own colours after escaping the text.

Ctrl-C stops the run that is going on; a second Ctrl-C quits (for a run of the command's own process, as soon as that
stop is recorded and the run has tidied up after its end, its tabs and the chat's records, five seconds at most for
each). For a run of the command's own process, closing the terminal, or SIGTERM, cuts
the run off instead: its end is recorded, and it can be resumed like a run that a stop of the daemon cut off (`dotx
resume RUN_ID`, or Continue on its page). A run handed to the daemon is stopped by them, as nothing follows it any more.
A `dotx` command that dies (killed, or crashed) records nothing: the daemon closes its run within half a minute, as cut
off by the command's death, and it can be resumed too; a run handed to the daemon goes on there, on its page.

- `--mode research` makes the run read-only
- `--model provider:model` picks the model for this run, for example `ollama:gpt-oss:20b-cloud`
- `--effort LEVEL` picks the reasoning level for this run (see [Models and providers](models.md#models-and-providers))
- `--approvals supervised|ask|auto|yolo` picks who answers the questions of the policy in this run: you, and before
  every change too (`supervised`), you (`ask`, the default), a review model (`auto`) or nobody (`yolo`);
  `--auto-approve` and `--yolo` are short for the last two. `chat` takes the same flags (see
  [Autonomy](autonomy.md#autonomy-approvals-goal-mode-and-the-end-of-a-run))
- `--goal-mode` / `--no-goal-mode` turns the check of the answer against the goal on or off for this run (`run` only)
- `--proof COMMAND` (repeat it, at most 5) holds the run's finish to a
  command that must exit 0, such as a test run; `--proof-timeout SECONDS` is each one's limit (300, at most `[shell] max_timeout_s`, 1800 by default). Dot
  runs them at the finish and sends the run back with their output while one fails (see
  [Autonomy](autonomy.md#autonomy-approvals-goal-mode-and-the-end-of-a-run)) (`run` only)
- `--thread ID` continues an earlier conversation; the line printed at the end of a run names its thread
- `--no-input` never prompts: every approval that would wait for you is denied and questions go unanswered. The same
  holds when standard input is not a terminal, and for a run handed to the daemon: the command answers its cards as
  the terminal (`cli`), so the caller is never kept waiting. A run of the daemon may also leave a question for you
  and go on without it, as a chat's run does: it stays on the run's page
- `--review` marks a code review (the pre-push hook's, item 1256): no list of chats shows its chat, neither the
  sidebar nor the iPhone app (item 2464), unless it waits for your answer, and it is never Dot's home chat; a link to
  it and the chat search still reach it. A
  review whose `--thread` chat was deleted starts in a new chat; any other run whose chat is gone is refused (item 1986).
  A review handed to the daemon whose chat still has a run under way (an earlier push's review of the branch) starts
  in a new chat too; any other run is refused in a busy chat (item 2065)
- `--thinking` shows the model's reasoning stream, `--verbose` the tool output and the token use
- a goal of `-` is read from standard input

`dotx harness` manages the versions of what a run's prompt takes from the harness, which [The harness](harness.md)
describes: `list`, `show [ID]`, `diff ID [--against ID]`, `set --summary TEXT [--habits FILE] [--tool-guidance FILE]
[--adopt]` (a component from a file, `-` for standard input, the other kept from the adopted version), `adopt ID
[--yes]` and `retire ID`. A version that may come from content others can write (the warning says what its run read,
also when it was composed of such versions) is adopted after a warning and a yes (`--yes` gives it beforehand; with no
terminal to ask on, it is not adopted); one whose text the gate for learned texts refuses now (`show` says so on a
`refused:` line) is not adopted at all, and the command says why and that `retire ID` sets it aside. The daemon reads
the adopted version as each run starts, so none of them needs a restart. `propose RUN_ID [--scope invariant|domain]`
asks the proposer for a candidate from one run; `step [--run ID] [--scripted]` runs one step of the improvement loop
now, its probes in processes of their own (`probe --ask FILE`, which the step starts), and `final [ID]` plays the final
set once under the adopted version; `--scripted` plays the references through the scripted model and has the roles
answer from a script, a check of the loop at no model's cost. `graph [--steps N]` draws the provenance (the newest N
steps, 50 by default, and four experiences a step) as a Mermaid flowchart, `steps` and `experiences` list the newest of
each, and `show ID` ends with the version's lineage.

## Code review before a push

`.claude/hooks/pre-push-review.sh`, the pre-push hook of Dot's own repository, has Dot review each push following
REVIEW.md, in research mode (it reads the code and cannot change it), with `dotx run --review`. `dotx review plan
--lines N --changed FILE --guide REVIEW.md` tells it what to run on (item 1663): `[code_review]` of `config.toml`,
which Settings › Models › Code review chooses ([Models](models.md)), for a change of N changed lines (added and removed)
whose paths `FILE` lists one per line. It prints `size small` or `size full`, `limit <seconds>`, then one
`try <model> <effort>` line per model in the order they are tried, and a `route` line saying why the first is the first:
the small change model first for a change of at most `small_max_lines` lines that touches no path REVIEW.md lists under
"Always needs a human", when one is chosen (`small`), else the review model; then the fallbacks, each once. When the
review model is on the Claude plan, two things send the review to the fallbacks that are not on the plan first, the
review model coming after them: the change touches a path REVIEW.md lists under "Always needs a human" and no
`high_risk` tier is named (`security`, item 1954: the plan's model refused 48 such diffs in a week as a cyber risk, and each was a try that gave no verdict),
and the plan's five-hour window is used up as far as 80 % or refuses calls and has not reset (`plan_spent`, item 1954),
as the newest step of Dot's own runs recorded it in the store, which `dotx review plan` reads without writing. Of 532
reviews on the plan in a week, 56 started with the window at 80 % or more, and 4 of the 6 that the usage limit then cut
would have started on the second model.

Three tiers (item 2617): `high_risk` names the models that review a change touching a path REVIEW.md lists under
"Always needs a human", and nothing else, such as an API model that is paid by the token: with it set, such a change is
reviewed by the review model and then by those models alone, at `fallback_effort` (`route high_risk`), and by those
first, the review model last, while the review model's Claude plan is spent (`route high_risk_plan_spent`); the
fallbacks, the cheap tier, review only the other changes, first when the plan is spent. For the Claude plan, then
OpenCode Go when its limit is hit, then the Anthropic API for the riskiest changes alone:

```toml
[code_review]
model = "claude_code:opus"
fallback = ["opencode_go:deepseek-v4.1-flash"]
high_risk = ["anthropic:claude-sonnet-5-5"]
```

With `high_risk` empty (the default) every change goes to `fallback` as above, so a table written before it means what
it meant. A model is named once among `model`, `fallback` and `high_risk`. Each try's model calls are retried with
backoff by its connector; when every try of the chain gave no verdict the push stops, and no model outside the chain is
asked. `dotx review plan` also prints a `why` line, the route in words, which the hook does not read.

The hook tries them in that order, in chats no list shows (the first in the branch's review chat, each next one in a
chat of its own), as long as one gives no verdict (a
`VERDICT: PASS` or `VERDICT: BLOCK` line: Claude refusing the diff, a plan that is spent and a failed run give none). A
`BLOCK` stops the push. The push stops too, with "could not be reviewed" and why, when no model gave a verdict, when the
review ran past `max_minutes` in all (the run is then stopped: `dotx run` asks Dot to stop it on SIGTERM), and when the
plan cannot be read; it never passes unreviewed. `git push --no-verify` skips it. A commit that passed is not reviewed
again, nor a push that only brings main in.

A push is reviewed from the newest commit of the branch that was reviewed here, one that passed or one whose review
`BLOCK`ed with findings, not from where the branch leaves main (item 1954; a first push that `BLOCK`s never reaches the
remote, so each round read the whole change again: in a week 319 of 593 reviews, 702 of 1 608 M tokens, were a later one
in a chat that had one). It does so only while main has not moved under the branch since that commit, and a review that
gave no verdict counts as read by nobody, nor does a `BLOCK` that counts no Important finding (the review could not read
the change or ran out of its budget). The reviewer is told to read only the files the change touches (listed in
`.git/claude-review/<commit>.paths`) and REVIEW.md, and, after a `BLOCK`, is given that review's file to check that each
Important finding in it is fixed by the new diff or still stands. A model that is not on the Claude plan is also told
its budget, 40 tool calls and four fifths of the time left in minutes, and to write its findings and the `VERDICT` line
at three quarters of either: DeepSeek reads the repository at about ten seconds a step and stopped at the time limit with
no verdict in 21 of its 61 reviews. A change under `src/dotagent` is also checked against the checked-in prompt surface (item 1971): the hook runs `uv run
python scripts/prompt_surface.py --check` on the checked-out branch, with nothing uncommitted under `src/dotagent` or the fixtures, before any model is asked, and stops the push with
`uv run python scripts/prompt_surface.py` as the fix when a fixture of `tests/fixtures/prompt_surface` is stale, since
that test runs on macOS only and a pull request's Linux jobs never see a stale one (main went red twice in a day). A hook
change applies to the owner only once their own checkout has pulled it.

## Import from Claude Code, OpenClaw or Hermes

`dotx import claude-code`, `dotx import openclaw` or `dotx import hermes` reads that app's files on this Mac and prints
what it would bring into Dot (item 2501). Nothing is written until `--apply`. The other app's files are only read.

It copies skill folders into Dot's skills folder, adds MCP servers to the Connectors record, and saves instruction and
memory notes as memory notes (split to the memory's length, marked as saved from outside content until you vouch for
one on the Memory page, found by their words until `dotx memory reindex`). A secret in a server's environment or
headers, and every `${NAME}` there, is written to Dot's `.env` as `MCP_<server>_<name>` (never a name `.env` holds
already), and the record keeps `${that name}`. A link, a pipe or a file past its size is named, never read. A value
that is not one line, or a `${NAME}` the source does not hold as one line, is not copied: the print says to enter it
on the Mac. A value that holds a secret beside a `${NAME}` leaves its server out. A server that runs a command is saved
with `enabled` false, so Dot does not start it. It is listed as off. Turn it on by setting `"enabled": true` for that
server in `connected-servers.json` (Dot's home) and restarting Dot. What each app's files are is under **Import from Claude Code, OpenClaw or Hermes** in
[Apps, MCP servers, skills and plugins](extending.md).
