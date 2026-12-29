# Food search and data quality design

## Problem

The test suite passed while common user actions failed, because tests used
three hand-named foods instead of the real TACO table. Measured on the first
release:

- "arroz branco", "feijao", "ovo cozido" and "linguiça" returned nothing. Over
  the 70-query relevance set, the right food ranked first 40% of the time.
- Days were cut at midnight UTC, so anything eaten after 21:00 in São Paulo
  counted for the next day.
- Negative and `NaN` quantities were stored.
- The "lose" goal could yield targets such as 752 kcal/day.
- `+5511...` and `5511...` created two users.
- The prompt offered manual macros for unknown foods, but no tool accepted them.
- `mcp>=1.0.0` resolved to 2.x, which removed `FastMCP`: fresh installs crashed.

## Decisions

**Search stays in Postgres.** The table has 593 rows and names follow a "head,
qualifier, qualifier" pattern, so lexical search with domain ranking is
sufficient, explainable and needs no embedding service. Stages run in order:
exact, typo-corrected, partial. The stage is returned as `match`, which lets
the agent confirm doubtful foods instead of logging them silently.

**Aliases live in code, not in a table.** They change together with the
relevance set that proves them, and a test rejects aliases without a target.

**A foreign food is worse than no food.** Two-letter corrections require the
same initial, and partial matches require the leading word. Unknown foods
return an empty list, and the agent asks for label values.

**Days follow one configured timezone** (`APP_TIMEZONE`). Per-user timezones
were rejected for now: the product targets Brazil and WhatsApp does not expose
the user's timezone.

**Deficits stop at 1,200 kcal (F) and 1,500 kcal (M)**, commonly cited minimums
without supervision. Users whose expenditure is already lower get maintenance.

**Integrity is enforced twice.** The domain layer produces messages the agent
can relay; database constraints catch everything else. They are `NOT VALID` so
that historical bad rows do not block an upgrade.

**The agent harness reads tools from the MCP server.** The hand-copied schemas
could drift, and bypassed the error classification used in production.

## Known gaps

- The server trusts the `phone` argument. Isolation between users depends on
  the prompt. Closing this needs the sender's identity injected by Genie or
  Omni outside the model's control.
- `mcp` is capped below 2. Moving to `MCPServer` and streamable HTTP is a
  separate change that must be validated with Genie.
- The relevance set was used for tuning. Real user queries should be added to it.
