# Testing

## Backend, MCP and agent (pytest)

```
pip install -r backend/requirements-dev.txt
cd backend
python -m pytest -q
```

The suite starts the real application with uvicorn on a free port and a throwaway SQLite
database (never your `twiggy.db`), then talks to it over HTTP:

| File | What it proves |
| --- | --- |
| `tests/test_api.py` | the original project's tests, still passing |
| `tests/test_commerce_rules.py` | eval-token contract, signup/login validation, protected routes, dataset served unchanged, search filters and ETA, diet and allergen filtering on every restaurant of a city, cart guardrails, budget, confirmation ids (missing, invalid, expired, reused, another user's, stale cart), above-₹2,000 confirmation, profile change after adding, lifecycle to DELIVERED, cancellation rules, user isolation, CORS |
| `tests/test_mcp_live.py` | the eight tools through the official MCP client: schemas, full order flow, `place_order` without a valid confirmation id, guardrails, closed restaurants, injected descriptions, isolation, public hostname |
| `tests/test_agent.py` | tool selection, confirm before ordering, multi-turn context, clarifying questions, allergen refusal with alternatives, no invented data, spoken limits, double confirmation, injection resistance (restaurant text and user text), "my usual", streaming and history, and the LLM loop against a scripted stub provider that misbehaves on purpose |
| `tests/test_security_fixes.py` | production JWT-secret rejection, required Compose secret, one-time confirmation under concurrent use, and evaluation-token throttling |
| `tests/test_llm_reliability.py` | 429 pacing, daily quota, timeout, incomplete streams, uncertain mutation blocking and order reconciliation |
| `tests/test_evaluation_runner.py` | checkpoint persistence across interruption and resume without repeating completed intents |
| `tests/test_guardrails.py`, `tests/test_mcp.py` | original unit tests |

Latest run, 23 December 2026: **73 passed** on Python 3.12.10; one Starlette/httpx
deprecation warning was emitted by the installed test dependency.

`tests/llm_stub.py` is a scripted OpenAI-compatible server, not a model. It exists to prove that
the code-level guardrails stop a badly behaved model (for example one that calls `place_order`
in the same turn as `preview_order`).

## MCP smoke test and evaluation (need a running backend)

```
python scripts/test_mcp_client.py [backend-url]
# PowerShell example; choose an isolated backend and a new report path:
$env:EVAL_API_URL="http://127.0.0.1:8001"
$env:EVAL_REPORT_PATH="evaluation_report_new.json"
$env:EVAL_MODE_REPORTS="1" # also checkpoint separate llm, deterministic, mixed-fallback and unclassified files
python scripts/run_evaluation.py
# After interruption, with the same backend/model/dataset:
$env:EVAL_RESUME="1"
python scripts/run_evaluation.py
```

The latest isolated deterministic run produced 36 passed, 0 failed and 4 not exercised,
with zero violations. See [the separate report](evaluation-deterministic-2026-12-23.json).
The existing root `evaluation_report.json` instead preserves a later Groq run (5 passed,
33 failed, 2 not exercised); older results may mix follow-up modes. The runner now writes each
result atomically, refuses to overwrite an existing report unless `EVAL_OVERWRITE=1`, and stops
on provider unavailability by default. It records mode and distinguishes provider-unavailable,
planner-fallback, failed, unexercised and not-run cases. Resume skips saved intents.
With `EVAL_MODE_REPORTS=1`, the runner refuses to overwrite existing mode reports without explicit
resume/overwrite. A mixed or fallback result is never counted in the LLM-only file.
`EVAL_REQUEST_DELAY_SECONDS` is an optional additional delay; server-side pacing handles the
configured provider rate. Pacing is not coordinated across processes.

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

Latest browser run: **18/18 checks passed**, with zero console/page errors. The audit ran the
script from a temporary copy and against an isolated database so existing screenshots and local
application data were preserved. On Windows, set `$env:PYTHONIOENCODING="utf-8"` before running
the script to prevent console encoding errors when printing the rupee symbol.

## Not covered

- A reliable full real-LLM workflow and post-fix 40-intent evaluation (rate limits and
  unsupported food claims were observed during representative trials).
- Claude Desktop, Cursor or MCP Inspector driven by hand.
- PostgreSQL/Docker Compose in this audit (no local PostgreSQL or Docker executable was available).
- The hosted deployment (requires account authorization and explicit deployment approval).
