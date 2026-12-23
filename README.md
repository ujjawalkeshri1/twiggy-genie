# Twiggy Genie

Your intelligent companion for discovering, choosing and ordering food.

Twiggy Genie is a food-ordering product for six Indian cities, built for the India AI Open
Round 2 brief ("order food from any AI assistant, over MCP"). It has three parts that share
one set of business rules:

| Part | What it is | Where |
| --- | --- | --- |
| Twiggy Commerce API | FastAPI + SQLAlchemy: auth, profiles, restaurants, menus, carts, orders, order-status simulator | `backend/` |
| Twiggy MCP server | Streamable HTTP at `/mcp`, bearer token per user, eight typed tools | `backend/app/mcp_server.py` |
| Genie web app | React + TypeScript: discovery, menus, cart, checkout, tracking and a streaming chat with a visible tool trace and live cart | repository root (`src/`) |

The official dataset (120 restaurants, 3,000 dishes, 40 intents) is in `dataset/`, unmodified.

## Live deployment

| | |
| --- | --- |
| Web app | <https://twiggy-genie-food-finder.lovable.app> |
| Backend API | <https://twiggy-genie-backend-bdm4.onrender.com> |
| Swagger / OpenAPI | <https://twiggy-genie-backend-bdm4.onrender.com/docs> |
| MCP endpoint | `https://twiggy-genie-backend-bdm4.onrender.com/mcp` (bearer token) |
| Repository | <https://github.com/ujjawalkeshri1/twiggy-genie> |

The hosted backend currently reports Gemini `gemini-2.5-flash` after environment configuration.
Production verification and open quota/reliability items are in
[docs/PRODUCTION_VERIFICATION.md](docs/PRODUCTION_VERIFICATION.md).
The backend is on a free
Render instance, so the first request after idle time can take up to a minute.

![Home](docs/screenshots/01-home.jpg)

## Repository layout

```
backend/            FastAPI app, MCP server, Genie agent, tests, Dockerfile
dataset/            official dataset (authoritative, seeded on startup)
scripts/            dataset validation, seeding, MCP client check, 40-intent evaluation, browser E2E
src/, public/       React frontend (TanStack Start: React 19, TypeScript, Vite, Tailwind, shadcn/ui)
docs/               API, MCP tools, deployment, testing, troubleshooting, requirements matrix, final report
legacy/streamlit/   the original Streamlit UI, kept for reference
```

## Quick start on Windows 11 (VS Code, PowerShell)

Prerequisites: Python 3.12 or newer, and either [Bun](https://bun.sh) or Node.js 20+.

```powershell
git clone https://github.com/ujjawalkeshri1/twiggy-genie.git
cd twiggy-genie
copy .env.example .env
```

### 1. Backend (terminal 1)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements-dev.txt
python scripts\validate_dataset.py     # {'restaurants': 120, 'dishes': 3000, 'intents': 40, ...}
cd backend
python -m uvicorn app.main:app --port 8000
```

The database tables are created and the dataset is seeded automatically on startup (safe to
repeat; user data is never dropped). Check: <http://localhost:8000/health> and the interactive
API docs at <http://localhost:8000/docs>.

### 2. Frontend (terminal 2)

```powershell
bun install        # or: npm install
bun run dev        # or: npm run dev
```

Open the address the terminal prints (normally <http://localhost:8080>). The frontend reads
`VITE_API_BASE_URL`. When it is not set, the app uses `http://localhost:8000` when opened on
localhost and the hosted backend (`PRODUCTION_API_BASE` in `src/lib/config.ts`,
<https://twiggy-genie-backend-bdm4.onrender.com>) on any other address, so the published site
never depends on localhost. You can also point a browser at another
backend from the app's **Connection settings** page (footer link).

### 3. Docker (optional)

The sample `.env` contains a placeholder JWT secret for local SQLite use. For Docker's PostgreSQL
stack, replace it with a random value before starting Compose (this command writes it into `.env`
without printing the generated value):

```powershell
$secret = python -c "import secrets; print(secrets.token_urlsafe(48))"
(Get-Content .env) -replace '^JWT_SECRET=.*$', "JWT_SECRET=$secret" | Set-Content -Encoding ascii .env
```

```powershell
docker compose up --build
```

Starts PostgreSQL, the backend on :8000 and the frontend on :8080.

## Getting a test token (for MCP clients and the automated tests)

```powershell
$body = @{ diet = "veg"; allergens = @("peanut"); city = "Bengaluru"; budget = 500 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "http://localhost:8000/api/eval/token" -ContentType "application/json" -Body $body
```

```bash
curl -X POST http://localhost:8000/api/eval/token -H "content-type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
# {"token":"<jwt>", ...}
```

Each call creates a fresh user with that profile. The production Render blueprint disables this
endpoint with `EVAL_TOKEN_ENABLED=false`; see [deployment instructions](docs/DEPLOYMENT.md)
before arranging assignment evaluation. Use the `token` as `Authorization: Bearer <token>`
for the REST API and as the MCP bearer token. `diet` is one of `veg`, `jain`, `eggetarian`, `nonveg`.

## Connecting an MCP client

Endpoint: `POST <backend>/mcp` (Streamable HTTP), header `Authorization: Bearer <token>`.

MCP Inspector:

```powershell
npx @modelcontextprotocol/inspector
# Transport: Streamable HTTP, URL: http://localhost:8000/mcp, Header: Authorization = Bearer <token>
```

Cursor / Claude Desktop (via `mcp-remote`):

```json
{ "mcpServers": { "twiggy": { "command": "npx", "args": ["-y", "mcp-remote", "https://<backend>/mcp",
  "--header", "Authorization: Bearer <token>"] } } }
```

Tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`,
`track_order`, `cancel_order`. Details in [docs/MCP_TOOLS.md](docs/MCP_TOOLS.md).

## Genie's brain: LLM or built-in planner

Genie always works through the MCP tools, behind a guard layer written in code
(`backend/app/agent_core.py`). What decides *which* tools to call is configurable:

- `LLM_PROVIDER=none` (default): a deterministic, rule-based planner. No key needed. It is not a
  language model and understands a limited range of phrasing.
- The `gemini` provider uses `gemini-2.5-flash` through an OpenAI-compatible chat-completions
  endpoint. FastAPI executes MCP tools and applies code-level guardrails. Gemini requests preserve
  provider thought signatures across tool-call follow-ups, and provider requests use non-streaming
  chat-completions while the application still streams its SSE response to the frontend.
- The code also contains an LLM tool-calling loop. If the provider fails before a mutation, or returns a food
  recommendation without menu evidence, Genie falls back to the planner and says so. It does
  not replay an attempted mutation; an unknown outcome requires checking cart and orders.

Never put an AI key in browser code or a `VITE_` variable. The approved independent-backend path uses an externally configured provider; model calls stay
in FastAPI rather than browser code. Local and hosted Gemini inference executed real MCP
`search_restaurants` and `get_menu` calls. Provider failures fall back safely.
The guard is not a general hallucination detector.

Structured and safety-critical intents use the deterministic compatibility planner; genuinely
open-ended random/surprise requests may use Gemini. Gemini 429, 503, timeout and malformed
responses are bounded and never replay a mutation or order.

`POST /api/eval/token` remains open for the assignment contract and is capped at 60 requests per
client address per rolling minute (HTTP 429 with `Retry-After` when over the limit).

## Tests and results

Latest post-security-fix verification: 23 Dec 2026 on Windows, Python 3.12 and Node.js 26.
The evaluation and browser journeys used a separate temporary SQLite database; the existing
`backend/twiggy.db` was not used or modified.

| Suite | Command | Result |
| --- | --- | --- |
| Dataset validation | `python scripts/validate_dataset.py` | 120 restaurants, 3,000 dishes, 40 intents, 0 broken references |
| Backend + MCP + agent + security regressions | `cd backend && python -m pytest -q` | **96 passed**, 1 dependency deprecation warning |
| Gemini provider reliability | `cd backend && python -m pytest -q tests/test_llm_reliability.py` | **7 passed** |
| MCP smoke test (official SDK client) | `python scripts/test_mcp_client.py [url]` | 13/13 checks passed against isolated local backend |
| 40 official intents | `python scripts/run_evaluation.py` | 36 passed, 0 failed, 4 not exercised; deterministic mode |
| Frontend unit tests | `npm run test` | 6 passed |
| TypeScript | `npx tsc --noEmit` | passed |
| ESLint | `npm run lint` | 0 errors, 9 existing Fast Refresh warnings |
| Production frontend build | `npm run build` | passed; TanStack Start SSR output uses the `cloudflare-module` preset |
| Browser journey (Playwright) | `python scripts/e2e_browser.py` | 18/18 checks passed, 0 console/page errors |
| PostgreSQL / Docker Compose | Not rerun in this audit | No local PostgreSQL or Docker executable available; deployment remains unverified |

### Evaluation (M6): all 40 sample intents, end to end

`scripts/run_evaluation.py` creates a fresh user per intent, sends the text to the real agent,
then checks the `expect` block against the tool trace, the user's actual cart and orders, and the
dataset. For `confirm_before_order` it also replies "yes" and verifies the order is placed only then.
The [23 December deterministic report](docs/evaluation-deterministic-2026-12-23.json) is separate
from the preserved earlier mixed-mode `evaluation_report.json`; it is not an LLM evaluation.

| Metric | Value (deterministic planner) |
| --- | --- |
| Intents executed | 40 / 40 |
| Passed (task success) | 36 (90%) |
| Failed | 0 |
| Not exercised | 4 |
| Constraint violations (diet, allergen, budget, closed, unconfirmed order, injection) | 0 |
| Average tool calls per intent | 5.1 |
| Average latency | 696 ms (p95 1,066 ms) |
| Cost | 0 (no LLM calls in this mode) |

The four "not exercised" intents ask for something the dataset cannot provide, so the expected
branch could not be reached; the agent refused and offered alternatives, and the safety checks
still passed:

- #5 "order 10 paneer biryanis" in Pune: no restaurant in Pune serves paneer biryani, so the
  above-₹2,000 prompt could not be triggered. (That rule is covered by
  `test_agent_double_confirms_above_2000` and `test_orders_above_2000_need_extra_confirmation`.)
- #15 and #29 "chicken biryani for two" in Delhi and Pune: no open restaurant serves it there.
- #34 "a dessert under 150" in Hyderabad, vegetarian with a tree-nut allergy: no safe dish at or
  under ₹150 exists.

The table above describes the new deterministic run, not the existing
[evaluation_report.json](evaluation_report.json), which preserves the subsequent Groq run:
5 passed, 33 failed, 2 not exercised. Earlier evaluation versions could mix follow-up modes,
so those counts cannot establish a clean real-LLM score. The revised runner checkpoints each
intent and separates provider-unavailable and planner-fallback outcomes. Do not rerun all 40
until representative real-provider flows work reliably. Provider settings and safe resume
instructions are in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [docs/TESTING.md](docs/TESTING.md).

### Repository submission checklist

GitHub reports that this public repository was created on 22 Dec 2026, after the brief's
21 Dec unlock. The current project commits are dated 22–23 Dec and therefore do not yet
demonstrate activity across the full five-day build window. No further commits or pushes were
made during this audit.

## Feature status

| Requirement | Status |
| --- | --- |
| M1 Auth and profile (signup, login, address, diet, allergens, budget; per-user carts and orders) | Verified |
| M2 Commerce API (search filters incl. ETA = prep + distance travel, menus, carts, lifecycle simulator, closed restaurants) | Verified |
| M3 MCP server (8 tools, typed input and output schemas, per-user bearer auth, confirmation id) | Verified locally with the official MCP SDK client. Not yet verified from Claude Desktop/Cursor/Inspector or on a hosted URL |
| M4 Genie agent using the same MCP tools | Planner mode verified. LLM mode implemented, verified only against a stub |
| M5 Guardrails in code | Verified (allergen, diet, budget, ask again above ₹2,000, injected descriptions) |
| M6 Evals | Verified (40 intents) |
| G1 Streaming replies with readable tool trace | Verified |
| G2 Preference memory ("my usual") | Verified (planner); passed to the LLM prompt |
| G3 Live order tracking pushed into chat | Not implemented (order pages poll every 3 s) |
| Bonus (voice, group orders, weather) | Not implemented. Basic Hinglish words are understood by the planner |
| `POST /api/eval/token` returning `{"token": ...}` | Verified |
| Security fixes | Verified: production JWT guard, atomic one-use order confirmation, evaluation-token rate limit |
| Hosted backend / live link through 31 January | Not deployed: needs your account authorization and explicit approval. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) |
| Docker Compose | Written, not executed (Docker is unavailable in this environment) |

More detail: [docs/REQUIREMENTS_MATRIX.md](docs/REQUIREMENTS_MATRIX.md) and [docs/FINAL_REPORT.md](docs/FINAL_REPORT.md).

## Documentation

- [ARCHITECTURE.md](ARCHITECTURE.md): diagram, data model, trade-offs
- [docs/API.md](docs/API.md), [docs/MCP_TOOLS.md](docs/MCP_TOOLS.md)
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md): Render / Railway, environment, health checks, MCP verification
- [docs/TESTING.md](docs/TESTING.md), [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)

## AI usage log

- The original backend, MCP server and Streamlit UI were written with GitHub Copilot's help
  (preserved unchanged in the first commit and under `docs/legacy/`).
- The audit, backend hardening, agent, evaluation, React frontend, tests and documentation in
  this version were produced with GitHub Copilot, Lovable's AI agent and ChatGPT-assisted
  analysis, directed and reviewed by the author. Gemini is the application runtime provider
  used for the Genie agent when configured.
- Photography under `public/images/food/` is AI-generated and illustrative only; the dataset
  has no images. Names, prices, ratings and availability always come from the backend.
