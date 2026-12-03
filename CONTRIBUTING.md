# Contributing to Dot

Thank you for helping. Dot works with your rights on your Mac, so a change is judged by what it lets a run do as much as
by how it reads.

## Before you start

- For anything larger than a fix, open an issue first and agree there on what the change should do.
- Report a security problem privately, as [SECURITY.md](SECURITY.md) says, never in an issue or a pull request.
- Everyone here follows the [code of conduct](CODE_OF_CONDUCT.md).

## Set up

Dot runs on macOS only. With Python 3.13, [uv](https://docs.astral.sh/uv/) and Node 22 or later (for the web
interface's checks only):

```bash
git clone https://github.com/senoldogann/Dot.git
cd Dot
uv sync
npm ci
uv run playwright install webkit   # for the few browser tests that drive Safari's engine
```

The checks every change passes are in [CLAUDE.md](CLAUDE.md#checks), and what each test marker needs in
[docs/development.md](docs/development.md). A change under `.github/` is audited by zizmor too; the same check here,
with `GH_TOKEN` set (`--offline` without it): `uvx zizmor@1.31.1 --min-severity low .`

## Tests

- A test calls no model and reaches nothing off this Mac: a scripted model plays the model, and a stand-in service on
  `127.0.0.1` or a local page plays the rest. Tests marked `live`, `internet` and `hosted` are the exceptions.
  `tests/conftest.py` fails a test whose own process connects elsewhere; a child process it starts is yours to keep
  local.
- Prefer the real thing to a mock: the real server, the real store, a real browser against a local page.
- Add the test a change needs, and check that it fails without the change.

## Code

- Data from outside (a file, an answer of a service) is validated into a model where it comes in.
- An error says what failed, with what was asked and what came back, and is raised where it happens. A fallback that
  hides a failure is not added.
- A new dependency: declare it in `pyproject.toml` with a lower bound from `uv.lock`, then run `uv lock`.
- A comment or a docstring says what the code does now, not how it came to be; naming the item that made it is fine.
- A CSS `:has()` stands only in the subject of its selector, never before a combinator or a pseudo-element: Chromium
  restyles the page at every change after one, and a streaming answer changes it at every word
  (`tests/js/hasrules.test.js`).

## Words on the screen

- A screen is in words that someone who knows no software reads at once: "Dot" and not "daemon", "task" and not "run",
  "key" and not "token". The words of a program (MCP, API, config, tool, preset...) stand under a closed **Details** or
  **Advanced** fold, or in the tooltip of an element marked `data-expert`.
- A button says what it does, an empty state what will be there and how to get it, an error what happened and what to
  do next; a page's first line says what it is for; one name stands for a thing on every screen, toasts included.
- Add a new screen to `tests/smoke/test_plain_words.py`, and a word to its list when one comes back.

## Pull requests

- Say what each change does, why, and how you checked it; the template asks for each. Write each commit message as a
  sentence that says what the change does.
- Item numbers, records and merging: [CLAUDE.md](CLAUDE.md#items-and-pull-requests).
