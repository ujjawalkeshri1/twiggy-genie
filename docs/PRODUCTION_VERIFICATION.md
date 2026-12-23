# Production verification — 23 December 2026

| | |
| --- | --- |
| Published frontend | <https://twiggy-genie-food-finder.lovable.app> |
| Backend API | <https://twiggy-genie-backend-bdm4.onrender.com> |
| Swagger / OpenAPI | <https://twiggy-genie-backend-bdm4.onrender.com/docs> |
| MCP endpoint (Streamable HTTP, bearer token) | `https://twiggy-genie-backend-bdm4.onrender.com/mcp` |
| Health | <https://twiggy-genie-backend-bdm4.onrender.com/health> |
| GitHub | <https://github.com/ujjawalkeshri1/twiggy-genie> |

Architecture: browser (TanStack Start React app on Lovable) -> FastAPI on Render -> PostgreSQL.
REST, the MCP server and the Genie agent all call `backend/app/services.py`. See
[ARCHITECTURE.md](../ARCHITECTURE.md).

**Agent mode: deterministic planner.** `/health` reports `agent_mode: deterministic`,
`llm_provider: null`. No real LLM inference has been verified on the hosted backend.

## Results

Status words: VERIFIED = exercised against the live service on this date; NOT VERIFIED = not exercised.

| Area | Result | How |
| --- | --- | --- |
| Published site serves the latest commit | VERIFIED | publish state reports commit `224735f`, no unpublished frontend changes |
| CORS | VERIFIED | preflight from the published and preview origins is allowed; an unrelated origin gets no `Access-Control-Allow-Origin` |
| Browser journey on the published URL | VERIFIED, 18/18 steps, 0 console errors | `scripts/e2e_browser.py` with `APP_URL` set to the published site: signup validation, signup, profile, discovery, filters, menu with blocked dishes, cart, preview, confirmation id, order, cancel, Genie chat order tracked to Delivered, extra confirmation above ₹2,000, logout, expired session, server-down state, phone and tablet layouts |
| Direct API checks | 36/40 passed | signup, login, duplicate/wrong password, profile, city, search, diet, allergen, budget, spice, cart, preview, place, cancel, chat, SSE stream, history, cross-account isolation, persistence after a fresh login |
| The 4 remaining API checks | fixed in code, NOT VERIFIED on Render | requests with no `Authorization` header returned 422; see below |
| MCP, official Python SDK client | VERIFIED, 13/13 | `python scripts/test_mcp_client.py https://twiggy-genie-backend-bdm4.onrender.com`: 401 without a token, `tools/list` returns exactly the eight tools, each tool called, `place_order` refused without a valid confirmation id |
| MCP cross-account | VERIFIED | a second account could not place with the first account's confirmation id, nor track or cancel its order; its own cart was empty |
| Persistence | VERIFIED (data), database engine NOT VERIFIED | an account and order created about 25 minutes earlier were still readable after a fresh login. The engine is not reported by the API; confirm `DATABASE_URL` points at PostgreSQL in the Render dashboard |
| Cold start | NOT VERIFIED | the server answered in under 0.3 s throughout; a sleeping instance could not be forced. The waking-up notice was tested with an artificially delayed health response |
| Backend test suite (local) | 73 passed | `python -m pytest -q` in `backend/` |
| Frontend unit tests | 6 passed | `bun run test` |
| TypeScript and production build | passed | platform typecheck and `bun run build` |
| Real LLM inference | NOT VERIFIED | no provider configured on the server |
| Claude Desktop / Cursor / MCP Inspector | NOT VERIFIED | only the SDK client was used |

## 401 instead of 422 for a missing token

Cause: `current_user` declared the `Authorization` header as required, so FastAPI rejected a
request without it as a validation error (422) before the auth check ran. No data was returned,
but 401 is the correct answer. `backend/app/services.py` and `backend/app/api_chat.py` now treat
the header as optional and raise 401 with `WWW-Authenticate: Bearer`; malformed and invalid
tokens were already 401. `test_protected_routes_reject_missing_and_bad_tokens` now requires
exactly 401 on seven routes. The hosted backend returns 401 once Render deploys this commit.

## Evaluation-token endpoint is off in production

`POST /api/eval/token` returns 404 on the hosted backend because `EVAL_TOKEN_ENABLED=false`
(the Render blueprint's hardened default, SEC-03). The assignment's evaluator obtains its token
from this endpoint. Set `EVAL_TOKEN_ENABLED=true` on Render before submission if the evaluator
will call it; issuance is rate-limited to 60 per client per minute. `scripts/test_mcp_client.py`
falls back to a temporary signed-up account when the endpoint is disabled.

## Temporary records in the production database

Created by these checks; nothing was deleted. All use `@example.com` addresses:

- `api-test-a-<timestamp>` and `api-test-b-<timestamp>` (three runs)
- `e2e-test-<timestamp>` (two browser runs)
- `mcp-test-<timestamp>`, `mcp-test-a-<timestamp>`, `mcp-test-b-<timestamp>`

Each has a few orders (placed, cancelled or delivered) and chat messages. To remove them, delete
users whose email matches `%-test-%@example.com` together with their carts, orders and chat rows.
