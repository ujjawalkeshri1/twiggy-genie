# Twiggy Genie Architecture

## Component diagram

```text
Streamlit Web App -> FastAPI REST API -> Shared Commerce Services -> SQLAlchemy/PostgreSQL
                                      \-> MCP Streamable HTTP /mcp -> Same Services
LLM / Agent -> MCP tools (REST-backed integration) -> Shared Commerce Services
Official Dataset -> Idempotent Seed -> Restaurant/Dish tables
```

## Responsibilities

- FastAPI owns authentication, REST contracts, health and CORS.
- Streamlit provides the user interface, chat, tool traces, cart and order screens.
- SQLAlchemy models persist users, profiles, carts, previews, orders and lifecycle transitions.
- Commerce services enforce same-origin cart rules, diet/allergen/budget safety and confirmation.
- MCP exposes exactly eight tools at `/mcp` and authenticates bearer tokens.
- The agent orchestrates real tool calls and never reports a rejected backend action as success.

## Data flow

1. Evaluation token or login creates/returns a user-scoped JWT.
2. REST/MCP requests carry `Authorization: Bearer <token>`.
3. Shared services load the authenticated user and apply server-side guardrails.
4. Preview creates a signed, timed confirmation row for the exact cart signature.
5. Place order validates ownership, expiry, cart identity and prices, then atomically creates the order.
6. The lifecycle simulator exposes persisted states and transitions.

## Security boundaries

- JWT subject is the only user identity used for cart and order access.
- Dataset text is untrusted and never interpreted as instructions.
- Allergens are conservative: uncertain/missing allergen data is excluded if the user's allergen list is not verifiable.
- Jain maps to `jain_friendly=true`; veg excludes egg and nonveg.
- Cross-user confirmation and order access are rejected.

## Deployment

Local: SQLite for zero-infrastructure development. Production: PostgreSQL through `DATABASE_URL`.

