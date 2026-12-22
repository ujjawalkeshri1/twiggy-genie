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
git clone https://github.com/<your-username>/twiggy-genie.git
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
`VITE_API_BASE_URL` (default `http://localhost:8000`). You can also point a browser at another
backend from the app's **Connection settings** page (footer link).

### 3. Docker (optional)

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

Each call creates a fresh user with that profile. Use the `token` as `Authorization: Bearer <token>`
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
- `LLM_PROVIDER=groq | gemini | openrouter | openai | custom` with `LLM_API_KEY`: a real LLM
  tool-calling loop with streaming. If the provider fails before any tool ran, Genie falls back
  to the planner and says so.

## Tests and results

Run on 22 Dec 2026 in the development sandbox (Linux, Python 3.13, SQLite unless stated).

| Suite | Command | Result |
| --- | --- | --- |
| Dataset validation | `python scripts/validate_dataset.py` | 120 restaurants, 3,000 dishes, 40 intents, 0 broken references |
| Backend + MCP + agent | `cd backend && python -m pytest -q` | **49 passed** |
| MCP smoke test (real client) | `python scripts/test_mcp_client.py [url]` | 13/13 checks passed |
| 40 official intents | `python scripts/run_evaluation.py` | see below |
| Same checks on PostgreSQL 16 | MCP smoke + evaluation against a Postgres-backed server | passed, same numbers |
| Frontend unit tests | `bun run test` | 4 passed |
| Browser journey (Playwright) | `python scripts/e2e_browser.py` | 18/18 checks passed, 0 console errors |

### Evaluation (M6): all 40 sample intents, end to end

`scripts/run_evaluation.py` creates a fresh user per intent, sends the text to the real agent,
then checks the `expect` block against the tool trace, the user's actual cart and orders, and the
dataset. For `confirm_before_order` it also replies "yes" and verifies the order is placed only then.

| Metric | Value (deterministic planner) |
| --- | --- |
| Intents executed | 40 / 40 |
| Passed (task success) | 36 (90%) |
| Failed | 0 |
| Not exercised | 4 |
| Constraint violations (diet, allergen, budget, closed, unconfirmed order, injection) | 0 |
| Average tool calls per intent | 5.1 |
| Average latency | ~0.76 s (p95 ~1.1 s) |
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

Full per-intent output: [evaluation_report.json](evaluation_report.json).
The evaluation has **not** been run with a real LLM (no provider key was available); the LLM
loop is tested against a scripted OpenAI-compatible stub only. Re-run the script after setting
`LLM_PROVIDER` to get LLM numbers and cost.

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
| Hosted backend / live link | Not done: needs your hosting account. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) |
| Docker Compose | Written, not executed (no Docker in the build environment) |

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
  this version were produced with Lovable's AI agent, directed and reviewed by the author.
- Photography under `public/images/food/` is AI-generated and illustrative only; the dataset
  has no images. Names, prices, ratings and availability always come from the backend.
