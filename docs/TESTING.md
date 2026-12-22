# Testing

## Backend, MCP and agent (pytest)

```
pip install -r backend/requirements-dev.txt
cd backend
python -m pytest -q          # 49 tests, about 35 seconds
```

The suite starts the real application with uvicorn on a free port and a throwaway SQLite
database (never your `twiggy.db`), then talks to it over HTTP:

| File | What it proves |
| --- | --- |
| `tests/test_api.py` | the original project's tests, still passing |
| `tests/test_commerce_rules.py` | eval-token contract, signup/login validation, protected routes, dataset served unchanged, search filters and ETA, diet and allergen filtering on every restaurant of a city, cart guardrails, budget, confirmation ids (missing, invalid, expired, reused, another user's, stale cart), above-₹2,000 confirmation, profile change after adding, lifecycle to DELIVERED, cancellation rules, user isolation, CORS |
| `tests/test_mcp_live.py` | the eight tools through the official MCP client: schemas, full order flow, `place_order` without a valid confirmation id, guardrails, closed restaurants, injected descriptions, isolation, public hostname |
| `tests/test_agent.py` | tool selection, confirm before ordering, multi-turn context, clarifying questions, allergen refusal with alternatives, no invented data, spoken limits, double confirmation, injection resistance (restaurant text and user text), "my usual", streaming and history, and the LLM loop against a scripted stub provider that misbehaves on purpose |
| `tests/test_guardrails.py`, `tests/test_mcp.py` | original unit tests |

`tests/llm_stub.py` is a scripted OpenAI-compatible server, not a model. It exists to prove that
the code-level guardrails stop a badly behaved model (for example one that calls `place_order`
in the same turn as `preview_order`).

## MCP smoke test and evaluation (need a running backend)

```
python scripts/test_mcp_client.py [backend-url]
python scripts/run_evaluation.py            # or EVAL_API_URL=<backend-url>
```

The evaluation never edits `dataset/intents.json` or its expectations. See the README for the
meaning of passed, failed and not exercised.

## Frontend

```
bun run test                 # unit tests (vitest)
```

Browser journey with Python Playwright (backend on :8000 started with
`SIMULATOR_STEP_SECONDS=6`, frontend on :8080):

```
pip install playwright && playwright install chromium
python scripts/e2e_browser.py
```

It registers an account (including invalid-form checks), updates the profile, filters
restaurants, opens a menu, adds a dish and changes quantity, previews, confirms and places an
order, cancels it, orders again through Genie and follows it to Delivered, checks order history,
signs out, checks protected pages, a wrong password, an invalid session token, a simulated
server outage, and phone and tablet layouts. Screenshots go to `evidence/screenshots/`.

## Not covered

- A real LLM provider (needs a key).
- Claude Desktop, Cursor or MCP Inspector driven by hand.
- The hosted deployment and Docker Compose.
