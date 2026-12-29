# Conversational Nutrition Agent on WhatsApp

[EN](README.md) - [PT](README.pt-BR.md)

[![tests](https://github.com/lucas54neves/conversational-ai-whatsapp/actions/workflows/test.yml/badge.svg)](https://github.com/lucas54neves/conversational-ai-whatsapp/actions/workflows/test.yml)

Tell it what you ate, the way you would tell a friend. It finds the foods,
does the math and keeps track of your day, without leaving WhatsApp.

![Conversation on the left, the tool calls behind it on the right](docs/assets/demo.png)

*Illustrative conversation in Brazilian Portuguese. The numbers are what the
tools return for these foods.*

- **No app and no forms.** Meals are logged in plain Portuguese, typos included.
- **Numbers come from a database, not from the model.** Calories and macros are
  computed from TACO, the Brazilian food composition table (593 foods bundled).
- **Mistakes are easy to fix.** Say "actually it was 200g" or "delete
  the last one" and the log is updated.
- **Users own their data.** It stays in your Postgres, and one message erases it.

## Try it in a minute

You only need Docker. No WhatsApp number or API key:

```bash
git clone https://github.com/lucas54neves/conversational-ai-whatsapp.git
cd conversational-ai-whatsapp
cp .env.example .env
docker compose up -d --build --wait mcp-server
docker compose exec mcp-server nutrition-demo
```

The demo connects to the server as a real MCP client and plays the tool calls
of a typical conversation: onboarding, search, logging, correction, summary,
a rejected input and data erasure.

## How it works

```mermaid
flowchart LR
    user([WhatsApp user]) <--> omni
    subgraph host [Host]
        omni[Omni<br/>channel bridge] <--> genie[Genie + Claude Code<br/>agent]
    end
    subgraph docker [Docker Compose]
        mcp[MCP server<br/>Python] <--> db[(Postgres<br/>TACO + meal logs)]
        seed[Migrations + seed] --> db
    end
    genie <-->|MCP over SSE| mcp
```

The model decides *what to do*; the server decides *what is true*. The agent
interprets the message and picks a tool, while validation, arithmetic, ranking
and data access live in tested Python and SQL.

| Tool | What it does |
|------|--------------|
| `search_food` | Finds TACO foods and reports how well they matched |
| `save_user_profile`, `get_user_profile` | Profile and daily targets (Mifflin-St Jeor) |
| `save_meals` | Logs several foods in one transaction, from TACO or label values |
| `list_meals`, `update_meal`, `delete_meal` | Corrects what was logged |
| `get_daily_summary`, `get_weekly_history` | Progress against targets |
| `delete_user_data` | Erases the profile and all meals |

## Engineering highlights

**Search built for how people type.** TACO says "Arroz, tipo 1, cozido"; people
say "arroz branco". Search ignores accents, maps everyday names, fixes typos
and ranks what people eat above raw or processed variants. On the
[70-query relevance set](tests/integration/data/search_cases.yaml), run against
the full table:

| | Plain Portuguese full-text search | Current search |
|---|---|---|
| Right food ranked first | 40% | 100% |
| Right food in the top 5 | 59% | 100% |

This is a regression set used to tune the ranking, not an unbiased benchmark:
expect lower accuracy on unseen queries. CI fails if it regresses.

**The model's input is never trusted.** Quantities, dates, phones and
hand-typed macros are validated in the server and again by database
constraints. Errors carry stable codes such as `validation_error` or
`profile_not_found`, so the agent knows whether to ask, retry or apologize.

**Details that matter in real use.** A 10 pm dinner counts for today, not for
tomorrow in UTC. A deficit never pushes the target below 1,200 kcal (women) or
1,500 kcal (men). The same number with or without `+55` formatting is the same user.

**Tested at four levels:** pure functions, tools against a real Postgres, the
MCP server over real SSE, and the agent loop with a scripted model. An opt-in
eval suite runs [20 conversations](tests/agent/eval/cases.yaml) against the
real Claude API. CI also builds the containers and runs the demo against them.

## Full setup with WhatsApp

You need the [host prerequisites](docs/operations.md#prerequisites) and an
Anthropic API key or an active `claude login` session.

```bash
cp .env.example .env && "${EDITOR:-nano}" .env  # set POSTGRES_PASSWORD at minimum
./scripts/setup.sh                              # installs tools, starts the stack, registers the agent
./scripts/pair-whatsapp.sh                      # scan the QR code with the WhatsApp app
```

Then message the paired number. `./scripts/doctor.sh` checks every component.

## Documentation

- [Operations](docs/operations.md): prerequisites, scripts, health checks, upgrades, troubleshooting
- [Development](docs/development.md): tests, evals and git hooks
- [Design specs](docs/specs/): the reasoning behind each major decision

## Limitations

- WhatsApp access uses Baileys, an unofficial protocol. Numbers can be banned;
  use a dedicated one. A commercial product should use the official Business API.
- The agent passes the user's phone number to the tools. The prompt forbids
  using someone else's number, but the server cannot verify the sender.
- The bundled TACO extract has gaps (no fluid cow's milk or cooked pasta, for
  example). The agent then asks for the values on the label.
- Targets assume a sedentary routine and are estimates, not medical advice.

## Project layout

```
.
├── agents/nutrition/     # agent prompt and model
├── mcp-server/           # Python MCP server: search, meals, profiles, summaries
├── db/                   # SQL migrations, TACO data and seeder
├── scripts/              # setup, pairing, health check, teardown
├── tests/                # unit, integration and agent (mock + eval)
├── docs/                 # operations, development, design specs
└── docker-compose.yml
```

## Adapting to a different domain

The orchestration is domain-agnostic. To build a different agent:

1. Replace `agents/nutrition/` with your agent and update `agent.yaml`
   (`model`, `promptMode`).
2. Replace `mcp-server/` with your tools, keeping the SSE endpoint at
   `http://localhost:8000/sse` (or update `.mcp.json`).
3. Replace `db/migrations/` and `db/seed/` with your schema and data.
4. To rename the agent, change `nutrition` in `register-agent.sh`,
   `configure-omni.sh`, `pair-whatsapp.sh` and `teardown.sh`.
