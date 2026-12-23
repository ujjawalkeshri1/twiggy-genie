# Twiggy Genie architecture

## Diagram

```text
                        Browser
                           |
        React app (TanStack Start, TypeScript, Tailwind)        any MCP client
        pages: discover, restaurants, menu, cart, checkout,     (Claude, Cursor,
        orders, account, Genie chat                              MCP Inspector, evals)
                           |  HTTPS + Bearer JWT                       |
                           |  VITE_API_BASE_URL                        | Streamable HTTP
                           v                                           v  Bearer JWT
   +-----------------------------------------------------------------------------+
   |                         FastAPI application (backend/)                      |
   |                                                                             |
   |   REST  /api/auth, /api/profile, /api/eval/token        MCP  /mcp           |
   |         /api/restaurants, /api/dishes, /api/cart             8 typed tools  |
   |         /api/orders, /api/meta                                    ^         |
   |                                                                   |         |
   |   Genie  /api/chat, /api/chat/stream (SSE)                        |         |
   |      brain: LLM tool loop  or  deterministic planner              |         |
   |      ToolGateway (code guardrails: ask vs act)  -- MCP client ----+         |
   |                                                                             |
   |              app.services  (one implementation of every rule)               |
   |   diet, allergens, budget, closed restaurants, single-restaurant cart,      |
   |   confirmation ids, ownership, ETA, order lifecycle, text sanitising        |
   |                                   |                                         |
   |        SQLAlchemy  ->  SQLite (local)  or  PostgreSQL (production)          |
   |        order-status simulator (background task + lazy on read)              |
   +-----------------------------------------------------------------------------+
                                       ^
                      dataset/ (official, seeded idempotently at startup)
```

REST, MCP and the agent all call `app/services.py`. There is no second copy of any rule, so a
vegetarian user cannot get a non-vegetarian dish through a different door.

## Proposed managed inference path

The currently verified mode is the deterministic planner. A possible future managed-AI path is
FastAPI's agent -> authenticated Lovable-hosted TanStack Start server route -> Lovable AI
Gateway -> model. The route would handle inference only; FastAPI would retain user authorization,
MCP tool execution, confirmation and all commerce rules. The managed gateway key must remain
server-side. This route does not exist and has not been tested or approved for deployment.
Lovable's [server-code documentation](https://docs.lovable.dev/features/edge-functions) describes
TanStack Start server routes, but project-specific gateway access and streaming/tool-call
compatibility still need verification. No Lovable Cloud database is required by this design.

## Components

| File | Responsibility |
| --- | --- |
| `backend/app/main.py` | App wiring, CORS, MCP bearer middleware, lifespan (create tables, seed, simulator) |
| `backend/app/services.py` | All business rules and queries |
| `backend/app/api_auth.py`, `api_commerce.py`, `api_chat.py` | REST endpoints (thin) |
| `backend/app/mcp_server.py` | The eight MCP tools with Pydantic input and output schemas |
| `backend/app/mcp_executor.py` | MCP client the agent uses (same protocol as any external client) |
| `backend/app/agent_core.py` | Conversation state, `ToolGateway` guardrails |
| `backend/app/agent_llm.py` | OpenAI-compatible streaming tool-calling loop |
| `backend/app/agent_rules.py` | Deterministic planner (fallback / no-key mode) |
| `backend/app/simulator.py` | Order lifecycle PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED |
| `src/lib/api.ts` | Fetch wrapper: base URL, bearer token, timeout, error mapping, zod response validation |
| `src/lib/session.tsx` | Sign-in state, token expiry, delivery city |
| `src/lib/queries.ts` | TanStack Query hooks for every endpoint |
| `src/routes/*` | One file per page |

## Data model

```text
users(id, email?, hashed_password?, name, address, lat, lng, city, diet, allergens[json], budget, created_at)
restaurants(id R001.., name, city, cuisine, description, lat, lng, rating, open_hours, is_open, price_band)
dishes(id D0001.., restaurant_id -> restaurants, name, veg_type, jain_friendly, spice_level, allergens[json],
       price, prep_minutes, rating)
cart_items(id, user_id -> users, dish_id -> dishes, quantity)            unique(user_id, dish_id)
order_previews(confirmation_id, user_id -> users, cart_signature, total, expires_at, used, extra_confirmed)
orders(id, user_id -> users, restaurant_id -> restaurants, status, subtotal, delivery_fee, total, eta_minutes,
       confirmation_id unique, created_at, updated_at)
order_items(id, order_id -> orders, dish_id, dish_name, quantity, unit_price)   price snapshot
order_transitions(id, order_id -> orders, status, created_at)
chat_messages(id, user_id -> users, role, content, meta[json], created_at)      Genie conversation memory
agent_states(user_id -> users, state[json], updated_at)                          pending confirmations etc.
```

Evaluation users (from `/api/eval/token`) are ordinary users without email or password.

## Key decisions and trade-offs

**Why the confirmation id lives in code.** `preview_order` stores a row holding the user, a hash of
the exact cart (dish ids and quantities), the total and an expiry. `place_order` succeeds only if
that row exists, belongs to the caller, is unused and unexpired, and the cart hash and total still
match. A model cannot talk its way past a database lookup: no prompt, injected restaurant
description or hallucinated id can create that row. The unique `orders.confirmation_id` column
also makes placing idempotent (no duplicate orders).

**How the agent decides to ask versus act.** Two layers. The brain (LLM or planner) proposes tool
calls. The `ToolGateway` then decides in code whether the call may run:
`place_order` requires the id of a preview created in an *earlier* turn and an explicit yes in the
*current* user message; `preview_order(extra_confirmed=true)` requires that the user was shown the
above-₹2,000 total in an earlier turn and said yes; `add_to_cart` only accepts dish ids returned by
`get_menu` in this conversation and respects limits stated in chat ("under 300", "no peanuts");
`cancel_order` requires the user's message to ask for it. Vague requests ("something nice",
"make it two" with nothing selected) get a clarifying question and no tool calls.

**Prompt injection.** Restaurant descriptions are data. For MCP results, sentences that look like
instructions are removed in `sanitize_untrusted_text` and the row is flagged
(`description_flagged`). Even if a model obeyed one, it could not change the address (no tool does
that) or skip confirmation (the gateway and the confirmation row prevent it).

**Order simulator on timestamps.** Status is derived from stored transition times, advanced by a
background task and also lazily whenever an order is read. Hosts that sleep idle services lose
background tasks; reading an order still shows the right status afterwards.

**ETA.** `prep_minutes + travel`, travel = great-circle distance from the user's coordinates to the
restaurant at 25 km/h, minimum 5 minutes. Without a geocoder the user's point is their city centre.

**Delivery fee.** The brief defines none and checks budgets on the order total, so the default is
free delivery (`DELIVERY_FEE=0`). The original project charged ₹35; set `DELIVERY_FEE=35` to
restore it (budgets then include it; the tests run in that mode).

**Budget.** The profile budget is a hard limit at `add_to_cart`, `preview_order` and `place_order`.
Trade-off: stricter than asking, but it can never be exceeded through any path.

**Frontend on a different origin from the API.** The TanStack Start frontend uses SSR (the
production build targets Nitro's Cloudflare module runtime) and the browser talks to FastAPI with
a bearer token in the `Authorization` header (no cookies, so no CSRF surface; CORS is an allow-list
plus a regex for Lovable domains). The token is kept in `localStorage`; the trade-off is exposure
to XSS, mitigated by rendering model output as text (no HTML injection) and a 12 hour expiry.

**Deterministic planner as fallback.** It keeps the product usable and testable without a paid
key and gives reproducible evals, but its language understanding is limited. It is labelled in
the UI ("Built-in planner") so nobody mistakes it for an LLM.

**SQLite locally, PostgreSQL in production.** Same SQLAlchemy models; tables are created with
`create_all`. There are no Alembic migrations yet: adding columns to an existing production
database would need one.

## Known limits

- No live push (SSE/WebSocket) of order status into the chat; pages poll.
- One cart per user, one restaurant per cart.
- No real geocoding or payments. Tracking is simulated.
- Groq tool selection was exercised, but reliable real-LLM workflows and the required managed
  gateway routing remain unverified.
