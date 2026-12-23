# Deployment preparation: Twiggy Genie

The React frontend is hosted by Lovable. The Python backend must be hosted separately as one
FastAPI/MCP web service plus persistent PostgreSQL. This is preparation only: nothing has been
deployed, and external account authorization and explicit deployment approval are still required.

## Deadline and hosting-plan constraints

The app and MCP endpoint must remain available through 31 January. Render documents that its free
Postgres databases expire 30 days after creation, shorter than the remaining deadline window from
23 December. Render free web services spin down after 15 minutes idle and can take about a minute
to wake. Do not rely on those free plans for the judging window; a durable database and
non-sleeping service may require paid plans. No paid resources have been created.

## Backend environment variables

The backend reads `.env` at the repository root or `backend/.env`. Production values belong in the
hosting provider's backend-only environment/secret settings. Never place a provider key in a
`VITE_` variable or commit it.

| Variable | Required | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | Yes | Persistent PostgreSQL connection URL. SQLite is for local development only; Render container filesystem is ephemeral. |
| `JWT_SECRET` | Yes | Random secret, at least 32 bytes. PostgreSQL startup rejects known placeholders and short values. Render blueprint generates this value. |
| `EVAL_TOKEN_ENABLED` | Production: `false` | Disables unauthenticated evaluation-token issuance with HTTP 404. Defaults to `true` for local assignment compatibility; the Render blueprint sets `false`. |
| `PORT` | Host supplied | Uvicorn binds to this port. |
| `CORS_ORIGINS` | Optional | Additional exact browser origins, comma-separated. |
| `CORS_ORIGIN_REGEX` | Only for a custom domain | Regex of allowed frontend origins. Default allows Lovable domains. |
| `LLM_PROVIDER` | Yes | Use `none` for deterministic-only hosting or `gemini` for the verified Gemini integration. |
| `LLM_API_KEY` | Gemini only | Server-only Gemini API key. Never place in `VITE_*`, browser code or Git. |
| `LLM_MODEL` | Gemini only | Verified local value: `gemini-2.5-flash`. |
| `LLM_BASE_URL` | Gemini only | Optional override; default preset is `https://generativelanguage.googleapis.com/v1beta/openai`. |
| `LLM_INPUT_COST_PER_MILLION`, `LLM_OUTPUT_COST_PER_MILLION` | Optional | Provider's current USD/M-token prices for evaluation cost estimates. Defaults are zero. |
| `LLM_TIMEOUT_SECONDS` | Optional | Provider timeout; default 45 seconds. |
| `LLM_MAX_STEPS`, `LLM_MAX_OUTPUT_TOKENS` | Optional | Maximum model/tool iterations (8) and output tokens per request (1024). |
| `LLM_MAX_CONCURRENT_REQUESTS` | Optional | Concurrent provider requests per process (1). |
| `LLM_REQUESTS_PER_MINUTE`, `LLM_TOKENS_PER_MINUTE` | Optional | Conservative per-process pacing; 0 disables proactive pacing. Set according to the provider account's actual limits. |
| `LLM_MAX_RETRIES`, `LLM_MAX_WAIT_SECONDS` | Optional | Bounded retries (1) and maximum pacing wait (5 seconds). Provider reset headers remain authoritative. |
| `EVAL_TOKEN_REQUESTS_PER_MINUTE` | Optional | Evaluation-token issuance limit per client (default 60). |
| `MCP_BASE_URL` | Usually unset | For one service, the agent calls its own MCP endpoint at `127.0.0.1:$PORT`. |
| `SIMULATOR_STEP_SECONDS` | Optional | Order transition interval; default 30 seconds. |
| `CONFIRMATION_TTL_MINUTES` | Optional | Preview confirmation lifetime; default 10 minutes. |
| `HIGH_VALUE_THRESHOLD` | Optional | Second-confirmation threshold; default ₹2,000. |
| `DELIVERY_FEE` | Optional | Default ₹0; budgets include this value. |
| `DATASET_DIR` | Nonstandard layout only | Not required in the Docker image; the official dataset is copied to `/srv/dataset`. |

`MCP_BASE_URL` is intentionally not set in the Render blueprint: host-injected `PORT` lets the
agent reach the API and `/mcp` within its own container. Do not point it at the public URL unless
the backend is moved to a separate service.

## Managed AI: proposed architecture, not implemented

Keep `LLM_PROVIDER=none` for the verified release. Existing provider presets call providers
directly and are not a verified Lovable gateway integration. Earlier Groq trials reached MCP
search but produced unsupported claims and HTTP 429 responses; no real-LLM evaluation is
certified.

An option for later approval is a Lovable-hosted TanStack Start server route that calls Lovable
AI Gateway with its managed, server-only project key. FastAPI's existing agent would call that
route using separate server-to-server authentication; FastAPI would continue executing all
authenticated MCP tools and enforcing commerce rules. The route must authenticate callers,
limit payloads, models and usage, avoid sensitive logging, and support the agent's streaming
and tool-call contract. Do not forward the gateway key to FastAPI or the browser.

This route does not exist, has not been authorized or tested, and requires a server-capable
host. Confirm project-specific gateway availability, model/tool compatibility, costs, privacy
and rate limits in Lovable before implementation. TanStack Start server routes can run without
the built-in database according to [Lovable's integration documentation](https://docs.lovable.dev/integrations/any-api);
do not enable Lovable Cloud or create a second database. Provider pacing in the current backend
is per process and is not coordinated across replicas.

## Render backend

The blueprint in `render.yaml` is configured for manual deploys (`autoDeploy: false`).

1. After a separately approved GitHub push and deployment, choose **New > Blueprint** and select
   this repository.
2. Confirm the Docker service uses root directory/context `.`, Dockerfile `backend/Dockerfile`,
   and health check `/health`.
3. Select persistent PostgreSQL whose retention lasts through 31 January. Set its connection URL
   as `DATABASE_URL`; use the generated `JWT_SECRET`.
4. Add exact frontend origin(s) to `CORS_ORIGINS` only if they are outside the default Lovable
   origin regex. Keep `LLM_PROVIDER=none`.
5. Use **Manual Deploy** only after explicit approval.

Without the blueprint, use **New > Web Service**, Docker runtime, root directory `.`, Dockerfile
path `backend/Dockerfile`, Docker context `.`, health check `/health`. The Dockerfile installs
`backend/requirements.txt`, copies the unchanged dataset to `/srv/dataset`, and starts Uvicorn on
the host-provided `PORT`. Startup creates SQLAlchemy tables and idempotently seeds the dataset.

## Railway backend

1. After authorization, choose **Deploy from GitHub repo**.
2. Set the repository root as the service root and `backend/Dockerfile` as the Dockerfile; context
   remains the repository root.
3. Attach persistent PostgreSQL and set `DATABASE_URL`; configure a random 32+ byte `JWT_SECRET`.
4. Set `LLM_PROVIDER=none`, configure CORS as above and generate a public domain in Networking.
5. Choose database and service plans that keep the endpoint available through 31 January.

No Railway account or resources have been accessed. Set `EVAL_TOKEN_ENABLED=false` explicitly
on Railway or any other public production backend.

## Frontend build/runtime and backend connection

The UI is TanStack Start SSR, not static-only Vite. The production build emits
`.output/server/index.mjs` and `.output/nitro.json` declares the `cloudflare-module` preset with
Wrangler `dev` and `deploy` commands. It is not a Node.js `server.js` deployment for Render/Railway
and must not be published as only the `public/` folder.

The Lovable-hosted frontend needs no environment variable: on any address other than localhost it
calls the hosted backend named by `PRODUCTION_API_BASE` in `src/lib/config.ts`
(`https://twiggy-genie-backend-bdm4.onrender.com`). If the backend moves, change that constant (or
set `VITE_API_BASE_URL` at build time, which overrides it) and republish. The address is public
configuration, not a secret. The backend's default `CORS_ORIGIN_REGEX` already allows
`*.lovable.app`; a custom domain must be added to `CORS_ORIGINS` on Render. The free Render
instance sleeps when idle, so the first request can take about a minute; the app shows a
"Waking up the Twiggy server" notice and retries reads meanwhile. Alternatively, the build output must be deployed to a
compatible Cloudflare Workers runtime; that target has not been deployed or externally tested.

For local development, `VITE_API_BASE_URL=http://localhost:8000`. The browser calls FastAPI
directly; it does not rely on SSR to proxy API requests.

## Verify after deployment

```text
GET https://<backend>/health
POST https://<backend>/api/eval/token -> 404 when EVAL_TOKEN_ENABLED=false
POST https://<backend>/mcp without Authorization -> 401
python scripts/test_mcp_client.py https://<backend>
EVAL_API_URL=https://<backend> EVAL_REPORT_PATH=<new-report-path> python scripts/run_evaluation.py
```

The health response must show the intended `agent_mode`. When explicitly enabled,
`/api/eval/token` is capped at 60 requests per client address per rolling minute
(429 with `Retry-After`); keep one backend process unless you add a shared rate limiter. Disabling
the endpoint prevents the assignment's automated token flow: coordinate a separately protected
evaluation deployment or compatible ingress with the evaluator before enabling it publicly. The
two scripts above require that token endpoint, so they cannot pass against the default disabled
production configuration. Use a
real MCP SDK client to verify all eight tools over HTTPS before calling the hosted integration
verified. Do not publish evaluator tokens or API keys.

## Database and operational notes

- Tables are created and the official dataset is upserted at startup; existing users, carts and
  orders are not dropped.
- All order, ownership, diet/allergen, budget and confirmation rules remain in
  `backend/app/services.py`.
- `POST /api/eval/token` is intentionally available for the assignment; its process-local
  per-client rate limit does not coordinate multiple workers or replicas. Disable it in public
  production unless an appropriately protected evaluation setup is required.
- The SQLAlchemy schema has no migrations. Any future model-column change needs a controlled
  migration before being applied to a live PostgreSQL database.

## Free-tier PostgreSQL migration risk

A Render Free Postgres instance expires 30 days after creation. It must not be assumed to remain
available through 31 January 2027. Before the evaluator deadline, verify the dashboard database
plan and creation date. Do not migrate or delete data without owner approval.

If it expires or is approaching expiry, the owner may create a free or paid replacement in the
same region, set the replacement `DATABASE_URL` on the backend, deploy once, and verify account,
cart and order persistence. Preserve an export/snapshot and keep the existing database running
until the replacement is verified. No migration or paid resource is authorized by this document.
