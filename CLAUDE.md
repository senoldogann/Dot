# Dot

Dot is an always-on autonomous agent for macOS: a Python 3.13 package (`src/dotagent`, the `dotx` command) whose daemon
serves a REST API and a web UI (`src/dotagent/server/static/`, no build step), and a Tauri desktop shell (`desktop/`).

```bash
uv run ruff format --check src tests
uv run ruff check src tests
uv run mypy src
uv run pytest tests/unit -q -n auto
uv run dotx eval check
uv run pytest tests/smoke -q -n auto -m "not live and not browser and not internet and not desktop and not hosted"
npm run check
```

- Point `DOT_HOME`, `DOT_LOG_DIR` and `DOT_CHROME_DIR` at throwaway folders for every test run and every `dotx` you run.
- `PLAN.md`, `reports/` and `config.toml` are the owner's local files: never commit them.
