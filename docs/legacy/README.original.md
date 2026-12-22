# Twiggy Genie

Twiggy Genie is a safety-first food-ordering application for the India AI Open Round 2 build.
It combines a FastAPI commerce backend, authenticated Streamable HTTP MCP server, persistent order lifecycle, and Streamlit web assistant.
The implementation uses the official 120 restaurants, 3000 dishes and 40 intents.

## Features

- Signup, login, profiles and JWT bearer authentication
- Evaluation token creation
- Restaurant discovery, menus, cart, preview, order, tracking and cancellation
- Exact MCP tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`
- Server-side diet, allergen, budget and confirmation guardrails
- Prompt-injection-resistant handling of restaurant descriptions
- Streamlit chat, tool timeline, restaurant/menu/cart/order views
- Docker Compose with PostgreSQL

## Prerequisites

- Python 3.12+ for deployment
- Docker Desktop for local containers
- Optional OpenAI-compatible credentials for paid LLM enhancement

## Local setup

```powershell
cd twiggy-genie
python -m pip install -r backend/requirements.txt
python scripts/validate_dataset.py
python scripts/seed_database.py
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another terminal:

```powershell
cd twiggy-genie
python -m streamlit run frontend/streamlit_app.py --server.port=8501
```

Set `TWIGGY_API_URL=http://127.0.0.1:8000` for the frontend.

## Evaluation token

```powershell
$body=@{diet="veg";allergens=@("peanut");city="Bengaluru";budget=500}|ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/eval/token" -ContentType "application/json" -Body $body
```

Use the returned `access_token` as `Authorization: Bearer <token>`.

## MCP

Endpoint: `http://127.0.0.1:8000/mcp`

Use a real Streamable HTTP MCP client:

```powershell
python scripts/test_mcp_client.py
```

## Tests

```powershell
cd backend
python -m pytest -q tests
cd ..
python scripts/validate_dataset.py
python scripts/seed_database.py
python scripts/run_evaluation.py
```

The 40-intent report is written to `evaluation_report.json`.

## Docker

```powershell
docker compose up --build
```

## Deployment

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). Production database: set `DATABASE_URL=postgresql+psycopg://...`. Set a strong `JWT_SECRET` and exact frontend CORS origin.

## Browser evidence

Install Chromium once:

```powershell
python -m pip install playwright
python -m playwright install chromium
python scripts/playwright_e2e.py
```

Screenshots are written to `evidence/screenshots/`; console and failed-network
results are written to `evidence/playwright-report.txt`.

## Submission description

Twiggy Genie is an AI food-ordering application with a safety-first commerce backend and authenticated MCP tools.
It provides real restaurant discovery, cart and order workflows, persistent lifecycle tracking, and a responsive chat interface.
It runs locally with Docker Compose and supports managed PostgreSQL and HTTPS production deployment.

## Source assumptions

- The official master specification in Pasted text #1 is used as the source of truth.
- The attached screenshot PDF was visually inspected and confirms the overview, mandatory requirements, scoring areas and submission checklist.
- Evaluation-city coordinates are documented demo defaults. Production address coordinates should come from an explicit geocoding flow.
- LLM provider credentials are optional; without credentials, the agent remains provider-independent and executes real deterministic tool-backed workflows.
