# Requirements matrix

Status words: **Verified** (exercised by a test or check that can fail, in this build),
**Implemented, unverified** (code exists, not exercised against the real thing),
**Not implemented**.

| # | Requirement (from the brief) | Found in the original project | What changed | Where | How it is verified | Status |
| --- | --- | --- | --- | --- | --- | --- |
| E1 | `POST /api/eval/token` with `{diet: veg/jain/eggetarian/nonveg, allergens, city, budget}` returns `{"token": ...}`, fresh user, usable as MCP bearer | Returned `access_token` only; rejected `eggetarian` with 422 | Returns `token` (+ `access_token`), accepts all four diets, normalises allergens | `api_auth.py`, `schemas.py` | `test_eval_token_matches_assignment_contract`, `scripts/test_mcp_client.py` | Verified |
| M1 | Sign up, log in, profile (address, diet, allergens, budget); carts and orders belong to one user | Present; weak validation; `eggetarian` unsupported | Email/password validation, diet normalisation, city coordinates follow city | `api_auth.py`, `services.py` | `test_signup_login_and_validation`, `test_protected_routes_*`, `test_lifecycle_tracking_cancellation_and_isolation`, browser steps 2, 3, 11 | Verified |
| M2 | Search with filters (cuisine, veg, price, rating, ETA = prep + distance travel) | City/cuisine/price band only; ETA used a fixed 25 minutes in search | Added veg/dietary, max price, min rating, max ETA with real distance; dish search | `services.search_restaurants`, `api_commerce.py` | `test_search_filters` | Verified |
| M2 | Menus, carts | Present; menu `allergens` was a JSON string; cart became unreadable if the profile changed | Allergens as list; blocked items flagged instead of crashing; clear cart | `services.py` | `test_dataset_is_served_unchanged`, `test_cart_*`, `test_profile_change_after_add_blocks_checkout` | Verified |
| M2 | Lifecycle PLACED -> ... -> DELIVERED by a simulator | Inline loop; cancelled orders had no transition | Timestamp-driven simulator (background + lazy), cancel recorded | `simulator.py`, `services.advance_order` | `test_lifecycle_tracking_cancellation_and_isolation` (also on PostgreSQL by hand) | Verified |
| M2 | Closed restaurants can't take orders | Present | Kept; also re-checked at preview and place | `services.py` | `test_cart_rejects_*`, `test_closed_restaurant_cannot_take_orders_over_mcp` | Verified |
| M3 | Eight tools with typed input and output schemas | Tools existed; outputs were untyped `dict` | Pydantic output models, described inputs | `mcp_server.py` | `test_exactly_the_eight_tools_with_typed_schemas` | Verified |
| M3 | Per-user auth at `/mcp` | Present | Pure ASGI middleware (streaming safe), works behind a public hostname | `main.py` | `test_protected_routes_*`, `test_mcp_users_are_isolated`, `test_mcp_works_behind_a_public_hostname` | Verified |
| M3 | Works from a real client (Claude Desktop, Cursor, MCP Inspector) | Tested with the SDK client | Same | `scripts/test_mcp_client.py` | Official MCP Python SDK client over Streamable HTTP: verified. Claude Desktop / Cursor / Inspector: not run | Implemented, unverified for those three clients |
| M3 | `place_order` never succeeds without a valid, unexpired confirmation id | Present | Kept; expiry, reuse, ownership, cart-hash checks all tested | `services.place_order` | `test_place_order_requires_valid_confirmation`, `test_expired_confirmation_is_rejected`, `test_duplicate_order_prevention_*`, `test_place_order_never_succeeds_without_valid_confirmation` | Verified |
| M4 | Genie web agent using the same MCP tools | Keyword matcher that always ran search + menu of the first restaurant; could not add, preview, place, track or cancel | Real agent: LLM tool loop or deterministic planner, both through an MCP client and code guardrails; conversation memory | `agent*.py`, `api_chat.py` | Planner tests and Groq MCP search trial; real-provider trials hit HTTP 429 and unsupported food claims | Planner: verified. Real LLM: partially exercised, reliability unverified |
| M4 | Streaming chat, visible tool calls, live cart panel | Not streaming | SSE endpoint; React chat with tool trace and live cart | `api_chat.py`, `src/routes/genie.tsx` | `test_chat_history_and_streaming`, browser step 9 | Verified |
| M5 | Never adds a dish with the user's allergen; never breaks diet | Present in services | Applied on every path, including search counts and agent suggestions | `services.py`, `agent_core.py` | REST, MCP and agent tests; evaluation reports 0 violations | Verified |
| M5 | Asks again above ₹2,000 | Server flag existed; no agent behaviour | Server refuses preview without `extra_confirmed`; gateway only allows it after an explicit yes in a later turn; UI dialog | `services.py`, `agent_core.py`, `src/routes/cart.tsx` | `test_orders_above_2000_need_extra_confirmation`, `test_agent_double_confirms_above_2000`, MCP test | Verified |
| M5 | Ignores instructions hidden in restaurant data | Claimed, not implemented (descriptions passed through verbatim) | Sanitiser + flag on MCP results; gateway makes obedience harmless | `services.sanitize_untrusted_text` | `test_injected_descriptions_are_neutralised_*`, `test_agent_ignores_injected_restaurant_text` | Verified |
| M6 | Eval script: 25+ intents end to end; task success, violations, tool calls, latency, cost | Script never called the agent; most checks were `pass` statements; reported 40/40 | Rewritten with real assertions; honest statuses | `scripts/run_evaluation.py` | [Deterministic run](evaluation-deterministic-2026-12-23.json): 36 passed, 0 failed, 4 not exercised, 0 violations; real LLM not verified | Planner verified |
| S1 | Production JWT secret is not a known/default value | Compose supplied a fixed fallback; short secrets could pass the startup guard | Compose now requires an operator value; PostgreSQL startup rejects placeholders and secrets shorter than 32 bytes | `docker-compose.yml`, `backend/app/main.py`, `backend/app/config.py` | `tests/test_security_fixes.py`; full suite: 58 passed | Verified |
| S2 | Order preview confirmation can be consumed only once, including concurrent requests | Read-before-write allowed concurrent order placement | Conditional update atomically claims a valid preview in the order transaction | `backend/app/services.py` | Concurrent-use regression test in `tests/test_security_fixes.py`; full suite: 58 passed | Verified on isolated SQLite |
| S3 | Assignment-compatible evaluation-token endpoint has bounded abuse control | Public endpoint could mint tokens without throttling | 60 requests per client per rolling minute; 429 with `Retry-After`; request/response contract unchanged | `backend/app/api_auth.py` | Rate-limit regression test; 40-intent run plus MCP smoke passed under quota | Verified; in-process only |
| S4 | Public production may disable evaluation identities | Process-local throttling alone does not protect a multi-worker public deployment | `EVAL_TOKEN_ENABLED=false` disables issuance; Render blueprint defaults false | `backend/app/api_auth.py`, `backend/app/config.py`, `render.yaml` | `test_eval_token_endpoint_can_be_disabled` | Verified locally; assignment evaluator needs an explicitly enabled, protected endpoint |
| G1 | Streaming replies with readable tool trace | No | Yes | as M4 | as M4 | Verified |
| G2 | Preference memory from past orders | No | "My usual" from order history | `services.usual_order`, `agent_rules.py` | `test_agent_remembers_the_usual_from_past_orders` | Verified (planner) |
| G3 | Live order tracking pushed into chat | No | No (pages poll) | | | Not implemented |
| B | Voice, group orders, weather suggestions | No | No | | | Not implemented |
| S | README (setup, .env.example, test logs, feature status, AI usage log), ARCHITECTURE.md | Partial | Rewritten | root | read | Done |
| S | Public GitHub repo, live link up until 31 Jan | Not done | Needs the author's accounts | `docs/DEPLOYMENT.md` | | Not done |
| D | Dataset preserved: 120 restaurants, 3,000 dishes, ids unchanged | Yes | Files byte-identical to the official ZIP | `dataset/` | `cmp` against the upload, `validate_dataset.py`, `test_dataset_is_served_unchanged` | Verified |

## Defects found in the original project during the audit

1. `/api/eval/token` did not match the brief (`access_token` instead of `token`; `eggetarian` rejected). The automated tests would have failed at the first step.
2. `evaluation_report.json` claimed 40/40, but the script never sent a single intent to the agent.
3. The "agent" was keyword matching with two hard-wired tool calls.
4. The Docker image looked for the dataset at `/dataset` and would crash on start.
5. Restaurant descriptions with injected instructions were returned verbatim to MCP clients.
6. `search_restaurants` ETA filter ignored distance.
7. CORS only allowed the Streamlit origin.
8. A cart could not be viewed after a profile change that made an item ineligible (500-style error).
9. Cancelling over MCP left no transition record; REST and MCP cancel logic were duplicated.
10. Tests such as `assert response.status_code in {200, 400}` could not fail.
