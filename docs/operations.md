# Operations

[EN](operations.md) - [PT](operations.pt-BR.md)

Installing, running, checking and resetting the full WhatsApp stack.

## Prerequisites

System packages on the host:

- Docker (with the `docker compose` plugin)
- Node.js 18+ **or** Bun
- `tmux`, `git`, `gh`, `jq`, `yq`, `curl`, `unzip`

Install hints:

| Tool   | Debian/Ubuntu                             | macOS (Homebrew)              |
|--------|-------------------------------------------|-------------------------------|
| docker | `sudo apt install -y docker.io`           | `brew install --cask docker`  |
| node   | `sudo apt install -y nodejs npm`          | `brew install node`           |
| bun    | `curl -fsSL https://bun.sh/install \| bash` | `brew install bun`         |
| tmux   | `sudo apt install -y tmux`                | `brew install tmux`           |
| gh     | see https://cli.github.com                | `brew install gh`             |
| jq     | `sudo apt install -y jq`                  | `brew install jq`             |
| yq     | `sudo snap install yq`                    | `brew install yq`             |
| unzip  | `sudo apt install -y unzip`               | `brew install unzip`          |

You also need an Anthropic API key **or** an active `claude login`
session. If you set `ANTHROPIC_API_KEY` in `.env`, Genie picks it up at
startup.

## What `setup.sh` does

`scripts/setup.sh` runs each step in order, aborting on the first failure.
Every step is itself idempotent, so re-running on a partially-configured
machine is safe.

1. `install-deps.sh` — verifies host packages.
2. `install-claude-code.sh` — installs the Claude Code CLI globally if
   missing.
3. `install-genie.sh` — runs Genie's official installer if `genie` is not
   on `PATH`.
4. `install-omni.sh` — runs Omni's official installer if `omni` is not on
   `PATH`.
5. `compose-up.sh` — `docker compose up -d --build`, then waits for the
   MCP server's TCP port.
6. `register-agent.sh` — adds the nutrition agent to Genie's directory,
   reading `model` and `promptMode` from `agents/nutrition/agent.yaml`.
7. `configure-omni.sh` — creates the WhatsApp instance, the Genie
   provider, the agent, and the route binding them.

Pairing is intentionally separate (`pair-whatsapp.sh`) because it requires
human interaction.

## Manual operation

Each script is also runnable on its own. They all source
`scripts/lib/common.sh`, which sets `set -euo pipefail` and loads `.env`.

- `scripts/install-deps.sh` — verifies host dependencies and prints
  install hints for any that are missing.
- `scripts/install-claude-code.sh` — installs the Claude Code CLI. No-op
  if `claude` is on `PATH`.
- `scripts/install-genie.sh` — installs Genie via its upstream
  installer. No-op if `genie` is on `PATH`.
- `scripts/install-omni.sh` — installs Omni via its upstream installer.
  No-op if `omni` is on `PATH`.
- `scripts/compose-up.sh` — brings up Postgres, the seeder, and the MCP
  server, then waits up to 60s for the MCP TCP port.
- `scripts/register-agent.sh` — registers the nutrition agent with
  Genie's directory. Detects an existing entry by name and skips.
- `scripts/configure-omni.sh` — creates four Omni resources (instance,
  provider, agent, route) idempotently.
- `scripts/pair-whatsapp.sh` — interactive. Detects existing pairing via
  `omni instances whoami` and confirms before logging out and re-pairing.
- `scripts/doctor.sh` — aggregated health check; prints
  "All systems go ✓" on full pass.
- `scripts/teardown.sh` — reverses the project state after explicit
  confirmation.

## Health check

`scripts/doctor.sh` runs the following in sequence:

- `genie doctor`, plus `genie serve` and its Omni bridge being up
- `omni status`
- `docker compose ps`
- TCP probe to `localhost:8000`
- `GET /healthz` on the MCP server, which fails unless it can query a
  seeded database
- Existence of the Omni provider that points at Genie

Each line is labelled `ok:` or `FAIL:`. The script exits 0 only when all
checks pass.

## Upgrading

`docker compose up -d --build` applies pending migrations before the MCP
server starts. Applied versions are recorded in `schema_migrations`, and
databases created by earlier releases are upgraded in place. Migration `003`
rewrites phone numbers as `+<digits>` and merges profiles that differ only in
formatting, so back up first if the data matters:

```bash
docker compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > backup.sql
```

Genie reads the agent prompt from `agents/nutrition/`, so pull prompt and
server changes together.

## Reset

`scripts/teardown.sh` confirms before doing anything, then:

- Deletes the Omni route, agent, provider, and instance for `nutrition`.
- Removes the `nutrition` entry from Genie's directory.
- Runs `docker compose down -v`, dropping the `pg_data` volume.

It does **not** uninstall Claude Code, Genie, or Omni globally. After
teardown, `./scripts/setup.sh` reproduces the original state.

## Troubleshooting

- **QR expired before scanning.** Re-run `./scripts/pair-whatsapp.sh`.
  The script confirms before logging out an active pairing.
- **`MCP server did not accept TCP on localhost:8000`.** Inspect
  `docker compose logs mcp-server`. The most common cause is a port
  conflict on 8000.
- **`omni providers test` fails.** Check `omni status` and
  `genie doctor`. Genie's embedded Postgres binds `127.0.0.1:19642`; if
  another process holds that port, set `GENIE_PG_PORT` before running
  `setup.sh` and restart Genie.
- **`db-seed` reports "already populated".** Not a failure. The seeder
  short-circuits when `taco_foods` already has rows.
- **`genie dir add` complains about an existing entry.** Already handled
  by `register-agent.sh`'s idempotency check; if you ran the command by
  hand, run `genie dir rm nutrition` first.
- **WhatsApp number banned.** Out of scope for this setup. Baileys uses
  an unofficial protocol; the only remedy is rotating numbers.
