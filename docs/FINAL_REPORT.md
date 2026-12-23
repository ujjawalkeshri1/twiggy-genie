# Final report (23 December 2026)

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
| Backend tests | 73 passed (including security and provider regressions) | VERIFIED |
| MCP tools through a real MCP client (SDK) | 8/8 tools, 13/13 smoke checks | VERIFIED |
| Official evaluation, deterministic planner | 40 executed: 36 passed, 0 failed, 4 not exercised, 0 errors, 0 constraint violations | VERIFIED on isolated SQLite |
| PostgreSQL 16 | Previously reported as verified before this audit; not rerun after security fixes | NOT REVERIFIED |
| Frontend typecheck/build, unit tests | TypeScript/build passed; 4 passed | VERIFIED |
| ESLint | 0 errors, 9 Fast Refresh warnings | VERIFIED WITH WARNINGS |
| Browser journey (desktop, tablet, phone) | 18/18 checks, 0 console/page errors | VERIFIED on isolated services |
| Genie with a real LLM provider | Groq calls selected MCP search, but produced unsupported food claims and hit HTTP 429 | PARTIALLY VERIFIED; RELIABILITY NOT ESTABLISHED |
| MCP from Claude Desktop / Cursor / Inspector | not run | IMPLEMENTED BUT UNVERIFIED |
| Docker Compose | Docker executable unavailable in this environment | IMPLEMENTED BUT UNVERIFIED |
| Running the frontend on Windows from a clone | local frontend returned HTTP 200; production hosting of SSR output is a separate concern | VERIFIED LOCALLY |
| Hosted backend, live link through 31 January | needs your Render/Railway account and approval | NOT DONE |
| GitHub repository | public, created 22 Dec after the 21 Dec unlock; origin/main matches the audited base commit; local audit changes are not pushed | PARTIALLY VERIFIED |
| G3 live tracking pushed into chat; voice; group orders; weather | | NOT IMPLEMENTED |

## Security checks

- Common credential-pattern scan found no matches; `.env` is ignored and `.env.example` has placeholders only. This is not a comprehensive secret-scanner attestation.
- Passwords hashed with bcrypt, never returned. JWT (HS256, 12 h). PostgreSQL startup refuses
  known placeholder secrets and secrets shorter than 32 bytes. Compose requires an explicit
  `JWT_SECRET`.
- Every cart, preview, order and chat thread is looked up by the token's user id; cross-user
  access is tested on REST and MCP.
- CORS: allow-list plus Lovable-domain regex; credentials (cookies) disabled.
- Frontend: responses validated with zod, request timeouts, post-login redirects restricted to
  in-app paths, model output rendered as text.
- Evaluation-token issuance is limited to 60 requests per client address per rolling minute
  (HTTP 429 with `Retry-After`). The in-process limiter is not shared across workers.
- Not implemented: general API rate limiting, account lockout, email verification, password reset.

## Latest audit and deployment status

The three findings documented in [docs/SECURITY_AUDIT.md](SECURITY_AUDIT.md) were fixed and
covered by regression tests: default/short JWT secret rejection, atomic one-use preview
confirmation, and evaluation-token throttling. The post-fix backend suite passed 58 tests.
Credential-pattern scanning found no common token/private-key formats in the seven-commit Git
history; this is a targeted pattern scan, not a dedicated secret-scanner attestation. `.env`,
the local database and generated build output are ignored and untracked. The official dataset
remains unchanged.

The 40-intent evaluation used the running deterministic agent, not canned results: 36 passed,
0 failed, 4 not exercised because dataset/profile combinations could not reach the expected
branch, 0 errors and 0 safety violations. Average latency was 560 ms (p95 893 ms); cost was
zero because no LLM provider was configured. That historical deterministic result was superseded
in [evaluation_report.json](../evaluation_report.json) by an older Groq evaluation: 5 passed,
33 failed, 2 not exercised. Its runner did not reliably separate follow-up modes; it is not a
clean measurement of real-LLM-only success.

The repository is public and was created after the brief unlocked. Its current project commits
span 22–23 December only, so the checklist requiring activity across the five-day build window
is not yet demonstrated. Do not manufacture historic commits; if required, make meaningful
commits on subsequent build days and obtain approval before pushing these audit changes.

The frontend is TanStack Start SSR and the production build declares Nitro's
`cloudflare-module` preset; it is not a static-only site or a Node server ready for Render/Railway.
Keep the current Lovable frontend or select a compatible Workers deployment after approval.
Backend Render/Railway settings and the PostgreSQL, secret, CORS and MCP requirements are in
[docs/DEPLOYMENT.md](DEPLOYMENT.md). No deployment or paid hosting resource was created.

At audit time the local app already answered on ports 8000 and 8080 and was left running. The
integration audit used separate ports and a temporary SQLite database to avoid mutating the
local user database. Real-provider conversations were subsequently exercised, but representative
workflows and hosted deployment remain unverified. Docker and local PostgreSQL were unavailable
for a fresh infrastructure run.

## Groq reliability work

The earlier log contained 39 HTTP 429 responses and 14 HTTP 200 responses, with no MCP 5xx or
timeout strings in that log. Rate limiting is confirmed, but does not explain every failed intent.
The configured account exposed both Groq `openai/gpt-oss-120b` and `openai/gpt-oss-20b`.
The lighter 20B model is a local trial, not a proven production choice: initial searches reached
MCP, but one spicy-budget request incorrectly returned no results, a peanut-free response made
unsupported menu claims, and the next request fell back after 429.

Provider retries are bounded, respect reset headers, and use configurable per-process concurrency,
request/token pacing, timeouts and iteration limits. The agent falls back after read-only calls
when the provider fails or a food recommendation lacks menu evidence. It does not replay an
uncertain mutation; if an order response is lost, it checks the owner's order by confirmation id.
Absence of a matching committed order remains unknown, not proof no order was placed. The
menu-evidence guard does not validate every model statement, so further real-provider validation
is required. Server-side ordering and authorization rules remain authoritative.

The evaluator now saves atomically per intent, resumes only against matching backend/model/dataset,
and separates planner fallback and provider unavailability from LLM success. The post-fix 40 was intentionally not run because representative Groq requests did not pass
reliably and quota was unavailable. A post-fix real 20B request for spicy vegetarian food under
₹200 reached search but lacked menu evidence; the planner returned three matching real dishes.
This is a fallback result, not a real-LLM pass. The existing report is preserved. No deployment,
push or commit was made.

## Release preparation update

On 23 December the complete regression gate was rerun against isolated deterministic services:
73 backend tests passed (one dependency warning), 4 frontend unit tests passed, TypeScript and
the production build passed, and ESLint reported 0 errors and 9 existing warnings. The official
MCP client passed 13 checks covering all eight tools. The browser journey passed 18 checks with
zero console/page errors; its first attempt stopped on a Windows console-encoding error and was
rerun successfully with UTF-8 output.

The separate [deterministic evaluation](evaluation-deterministic-2026-12-23.json) records 40
executed, 36 passed, 0 failed, 4 not exercised, 0 errors and 0 constraint violations. It used
no LLM calls and does not establish real-model reliability. The earlier mixed-mode report was
preserved. Dataset validation found 120 restaurants, 3,000 dishes, 40 intents and no missing
references. A common-pattern scan of tracked/untracked files and available Git history found no
matches; this is not comprehensive secret-scanning assurance.

GitHub `main` was one commit ahead (`26d0f1d`, adding the Lovable north-star file) when fetched.
No merge, commit or push was performed. PostgreSQL, Docker, hosted deployment and the proposed
Lovable AI gateway route remain unverified. See [deployment preparation](DEPLOYMENT.md).

The original PDF is not present in this workspace; requirements were cross-checked against the
existing traceability documents and unchanged official dataset, not re-read from the PDF.
Project instructions require the Lovable managed AI gateway. Existing Groq presets call Groq
directly and no gateway credential/configuration was found locally, so the real-model release
path is blocked pending Lovable configuration. No new real LLM calls were made in this update.

The agent now gives the model one bounded chance to retrieve a menu after an unsupported
search-only answer, and buffers model text until the menu-evidence check completes. This is
covered by a scripted-provider regression, not a real-model reliability claim; menu evidence
alone does not validate every free-form claim. A public deployment can disable evaluation-token
creation using `EVAL_TOKEN_ENABLED=false`, the Render blueprint default. An assignment evaluator
that relies on this endpoint needs an explicitly enabled, appropriately protected setup.
The evaluator can optionally checkpoint separate LLM, deterministic, mixed/fallback and
unclassified reports; no new 40-intent run was started.

The latest complete backend run passed 73 tests.
The frontend checks passed with nine existing lint warnings; the isolated MCP smoke passed 13
checks, and the isolated browser journey passed 18 checks with no console/page errors. PostgreSQL,
Docker and public hosting were not available for verification.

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
- Approval to push the current local audit changes; no commit or push has been made.
