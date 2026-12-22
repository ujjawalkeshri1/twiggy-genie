# Final report (22 December 2026)

## Original architecture

Streamlit page -> FastAPI REST -> shared services -> SQLite. MCP server mounted in the same app.
A keyword-matching `/api/chat`. Evaluation script that did not exercise the agent.

## Final architecture

React app (TanStack Start, TypeScript, Tailwind, shadcn/ui, TanStack Query) -> FastAPI REST and
SSE -> shared services -> SQLite or PostgreSQL. MCP at `/mcp` on the same services. Genie agent
(LLM tool loop or deterministic planner) -> code guardrails -> MCP client -> `/mcp`.
See `ARCHITECTURE.md`.

Note on the frontend stack: you asked for React + Vite + React Router. Lovable's web apps are
React + TypeScript + Vite + Tailwind + shadcn/ui with TanStack Router (TanStack Start) rather
than React Router, so the app uses TanStack Router. Everything else matches the request.

## Files

**Preserved unchanged:** `dataset/*` (byte-identical to the official ZIP), `backend/app/security.py`,
`backend/app/seed.py`, `backend/tests/test_guardrails.py`, `backend/tests/test_mcp.py`,
`scripts/seed_database.py`, `scripts/validate_dataset.py`, the original documents under `docs/legacy/`,
and the Streamlit UI under `legacy/streamlit/`. The whole original project is the first commit.

**Modified (backend):** `config.py`, `database.py`, `models.py` (two new tables), `schemas.py`,
`services.py`, `api_auth.py`, `api_commerce.py`, `api_chat.py`, `main.py`, `mcp_server.py`,
`mcp_executor.py`, `agent.py`, `requirements.txt`, `Dockerfile`, `tests/test_api.py` (one assertion,
for the allergens list), `scripts/run_evaluation.py`, `scripts/test_mcp_client.py`, `docker-compose.yml`,
`.env.example`, `.gitignore`.

**Created (backend):** `agent_core.py`, `agent_llm.py`, `agent_rules.py`, `simulator.py`,
`tests/conftest.py`, `tests/test_commerce_rules.py`, `tests/test_mcp_live.py`, `tests/test_agent.py`,
`tests/llm_stub.py`, `pytest.ini`, `requirements-dev.txt`, `Procfile`, `render.yaml`,
`scripts/e2e_browser.py`.

**Created (frontend):** everything under `src/` and `public/` (12 pages, API client, session,
queries, chat stream, design system, components, 56 photographs).

**Removed:** nested copies of the dataset (`.official_dataset/`, `twiggy_genie_v1.zip`), old
Streamlit screenshots, `streamlit`/`playwright`/`openai`/`alembic` from backend requirements
(unused by the backend).

## Results

| Area | Result | Status |
| --- | --- | --- |
| Backend tests | 49 passed | VERIFIED |
| MCP tools through a real MCP client (SDK) | 8/8 tools, 13/13 smoke checks | VERIFIED |
| Official evaluation, planner mode | 40 executed: 36 passed, 0 failed, 4 not exercised, 0 constraint violations | VERIFIED |
| PostgreSQL 16 | MCP smoke test, evaluation and full lifecycle passed | VERIFIED |
| Frontend typecheck/build, unit tests | clean; 4 passed | VERIFIED |
| Browser journey (desktop, tablet, phone) | 18/18 checks, 0 console errors | VERIFIED |
| Genie with a real LLM provider | tool loop tested against a scripted stub only | IMPLEMENTED BUT UNVERIFIED |
| MCP from Claude Desktop / Cursor / Inspector | not run | IMPLEMENTED BUT UNVERIFIED |
| Docker Compose | no Docker in the build environment | IMPLEMENTED BUT UNVERIFIED |
| Running the frontend on Windows from a clone | not possible to test here | IMPLEMENTED BUT UNVERIFIED |
| Hosted backend, live link | needs your Render/Railway account | NOT DONE |
| GitHub repository | must be connected from Lovable's project settings by you | NOT DONE |
| G3 live tracking pushed into chat; voice; group orders; weather | | NOT IMPLEMENTED |

## Security checks

- No secrets in the repository; `.env` ignored; `.env.example` has placeholders only.
- Passwords hashed with bcrypt, never returned. JWT (HS256, 12 h). The service refuses to start on
  PostgreSQL with the default `JWT_SECRET`.
- Every cart, preview, order and chat thread is looked up by the token's user id; cross-user
  access is tested on REST and MCP.
- CORS: allow-list plus Lovable-domain regex; credentials (cookies) disabled.
- Frontend: responses validated with zod, request timeouts, post-login redirects restricted to
  in-app paths, model output rendered as text.
- Not done: rate limiting, account lockout, email verification, password reset.

## Decisions you should know about

1. **Delivery fee default changed from ₹35 to ₹0** so budget checks match the brief's "total".
   `DELIVERY_FEE=35` restores the old behaviour.
2. **Menu `allergens` is now a list**, as in the dataset (was a JSON string).
3. **The profile budget is a hard cap** on the cart, not a prompt.
4. **Evaluation honesty:** four intents cannot be exercised with this dataset and are reported
   as such rather than as passes.

## Remaining external dependencies

- A host and PostgreSQL database for the backend (your accounts).
- The backend's public URL, to set `VITE_API_BASE_URL` for the published frontend.
- Optionally an LLM key (Groq, Gemini, OpenRouter or OpenAI).
- GitHub connection from Lovable: Project settings > Git.
