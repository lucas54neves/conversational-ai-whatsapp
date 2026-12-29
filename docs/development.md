# Development

[EN](development.md) - [PT](development.pt-BR.md)

Tests, evals and git hooks.

## Tests

The Python test suite lives at the repo root under `tests/`, split
into `tests/unit/` (pure functions, no I/O) and `tests/integration/`
(Postgres-backed via [testcontainers](https://testcontainers.com/)).
The integration layer spins up `postgres:16-alpine` automatically and
tears it down at the end of the session — no `TEST_DATABASE_URL` to
export and nothing to start by hand.

The venv is created directly from `pyproject.toml` — the `test` extra
under `[project.optional-dependencies]` declares pytest, testcontainers,
psycopg2, anthropic, and pyyaml, and the `nutrition-tools` MCP package is
pulled in via the local path dependency declared at the project root.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[test]"

pytest tests/unit/         # fast loop, no Docker
pytest tests/integration/  # spins up an ephemeral Postgres container
pytest                     # full suite
pytest -m "not integration"  # shorthand for unit-only
```

If you don't want to activate the venv, call the binaries directly:
`./.venv/bin/pytest`.

The integration layer needs a working Docker socket. If you can run
`docker compose` you are already set.

If `pytest` fails at collection with `ModuleNotFoundError: No module
named 'nutrition_tools.errors'` (or a similarly missing submodule),
clear a stale build cache from a previous install:

```bash
rm -rf mcp-server/build
pip install -e ./mcp-server  # reinstall the MCP server in editable mode
```

`.github/workflows/test.yml` runs the suite on Python 3.11 and 3.13 with a
90% coverage floor, lints the code, and starts the real containers to run
`nutrition-demo` against them, on every push and pull request.

### Search relevance

`tests/integration/data/search_cases.yaml` lists typical user queries and the
TACO food each one should return. `test_search.py` runs them against the full
table and fails if a relevant food is missing from the top 5 or if top-1
accuracy drops below 95%. When a user query returns the wrong food, add it
there first, then fix `search.py`.

### Agent reasoning tests

A third tier under `tests/agent/` exercises the nutrition agent's
tool-call decisions. It is split into two layers:

- **Mock tier** (`tests/agent/mock/`) — drives the agent loop with
  `FakeAnthropicClient`, asserts on exact tool-call sequences and
  the resulting `users` / `meal_logs` state. No API key, no real
  LLM cost. Runs in the default `pytest` invocation, in the
  pre-commit pytest hook, and in `.github/workflows/test.yml`.
- **Eval tier** (`tests/agent/eval/`) — drives the same harness
  against the real Anthropic API using the production system prompt
  and model. Cases live in `tests/agent/eval/cases.yaml` (one YAML
  entry per scenario). The runner records pass/fail per case and
  fails the suite when the aggregate pass rate drops below
  `PASS_RATE_THRESHOLD = 0.85` (declared at the top of
  `tests/agent/eval/test_runner.py`).

```bash
pytest tests/agent/mock/                          # mock tier (default)
ANTHROPIC_API_KEY=... pytest -m agent_eval -v     # eval tier (real API)
```

Without `ANTHROPIC_API_KEY` the eval tier skips cleanly, so the
default `pytest` invocation always works offline.

The eval tier also runs nightly via `.github/workflows/eval.yml`
(`workflow_dispatch` + `cron: "0 6 * * *"`). Results appear under
the Actions tab; failures notify by GitHub's standard email path.
The workflow needs the repo secret `ANTHROPIC_API_KEY` to be set
before it can produce a green run.

Adding new cases:

- **Mock**: add a function to the relevant `tests/agent/mock/test_*.py`
  following the existing pattern (script `FakeAnthropicClient`,
  assert `result.tool_calls` and DB state).
- **Eval**: append a YAML entry to `tests/agent/eval/cases.yaml`. No
  code change required. Tune `PASS_RATE_THRESHOLD` only as an
  explicit PR.

## Git hooks

The repo uses [`pre-commit`](https://pre-commit.com/) to run lint,
format, and the test suite before every commit, and to validate that
commit messages follow
[Conventional Commits](https://www.conventionalcommits.org/). The
configuration lives in `.pre-commit-config.yaml`.

### Bootstrap (one-time per clone)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install --upgrade pip
pip install -e ".[test,dev]"
pre-commit install
pre-commit install --hook-type commit-msg
```

### What runs

On `git commit` the following hooks run in order, and any failure
aborts the commit:

- Hygiene checks: trailing whitespace, end-of-file newline, YAML / TOML
  / JSON syntax, merge markers, large files.
- `ruff check --fix` and `ruff format` on staged Python files.
- The full `pytest` suite, including the Postgres testcontainer used by
  integration tests (see [Tests](#tests)).

On the commit message the `conventional-pre-commit` hook validates the
format and rejects messages that do not start with one of the eight
types declared in [`AGENTS.md`](../AGENTS.md#git-commits): `feat`, `fix`,
`docs`, `chore`, `refactor`, `test`, `ci`, `build`.

### Activate the venv before committing

The pytest hook calls `pytest` from `PATH` (`language: system` in the
config), so **your `.venv` must be activated** when you run
`git commit`. If git cannot find `pytest`, the hook fails with
`Executable pytest not found`. Run `source .venv/bin/activate` before
committing.

### Escape hatches

- `git commit --no-verify` — skips every hook, including the
  commit-message validator. Use sparingly for WIP commits you intend to
  clean up.
- `SKIP=pytest git commit -m "..."` — runs lint, format, and
  commit-message validation but skips only the slow test hook. Useful
  when iterating on docs or config and you know tests are unaffected.

CI runs the full pytest suite on every push
(`.github/workflows/test.yml`), so anything bypassed locally is still
caught before merge.
