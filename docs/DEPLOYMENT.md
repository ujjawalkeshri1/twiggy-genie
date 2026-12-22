# Deploying the backend (FastAPI + MCP)

The React frontend is hosted by Lovable. The Python backend must be hosted separately; it is a
single web service plus a PostgreSQL database. Nothing here has been executed for you: these
steps need your own hosting account.

## What you need

1. A PostgreSQL database that stays up until 31 January. A free Neon or Supabase database works.
   Copy its connection string (`postgresql://user:password@host/db?sslmode=require`).
2. A host for a Docker or Python web service: Render or Railway.

Check each provider's current free-plan limits before relying on it: free web services commonly
sleep when idle (the first request after a pause can take up to a minute, which automated tests
may not wait for) and some free databases expire after a fixed period. If your service sleeps,
keep it warm with an uptime monitor that requests `/health` every few minutes, or use a paid
instance for the judging period.

## Environment variables

| Variable | Required | Value |
| --- | --- | --- |
| `DATABASE_URL` | yes | PostgreSQL URL. Without it the service uses a SQLite file that is lost on every restart |
| `JWT_SECRET` | yes | long random string: `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `CORS_ORIGINS` | no | extra exact frontend origins, comma separated. Lovable preview and published domains are already allowed by `CORS_ORIGIN_REGEX` |
| `CORS_ORIGIN_REGEX` | only for a custom domain | regex of allowed origins |
| `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL` | no | see `.env.example`. Leave `none` for the built-in planner |
| `MCP_BASE_URL` | no | leave empty; the agent calls its own `/mcp` on `127.0.0.1:$PORT` |
| `PORT` | set by the host | the start command binds to it |

## Render

1. Push this repository to GitHub.
2. Render dashboard: **New > Blueprint**, choose the repository. `render.yaml` defines the service
   (Docker, `backend/Dockerfile`, health check `/health`).
3. When asked, paste `DATABASE_URL`. `JWT_SECRET` is generated. Add `LLM_API_KEY` if you use an LLM.
4. Deploy. Your URL looks like `https://twiggy-genie-api.onrender.com`.

Without the blueprint: **New > Web Service**, runtime Docker, Dockerfile path `backend/Dockerfile`,
Docker context `.` (repository root), health check path `/health`.

## Railway

1. **New Project > Deploy from GitHub repo**.
2. Settings: Builder Dockerfile, Dockerfile path `backend/Dockerfile`.
3. Add a PostgreSQL plugin (or use Neon) and set `DATABASE_URL`, `JWT_SECRET`.
4. Generate a public domain under Networking.

## Without Docker (any Python host)

```
pip install -r backend/requirements.txt
cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT
```
The repository's `dataset/` folder must be present next to `backend/` (or set `DATASET_DIR`).

## After deploying: verify the live endpoints

```
curl https://<backend>/health
# {"status":"ok", ... "agent_mode":"deterministic" or "llm"}

curl -X POST https://<backend>/api/eval/token -H "content-type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
# {"token":"..."}

curl -i -X POST https://<backend>/mcp        # must be 401 without a token

python scripts/test_mcp_client.py https://<backend>            # 13 PASS lines
EVAL_API_URL=https://<backend> python scripts/run_evaluation.py
```

Then connect MCP Inspector, Cursor or Claude Desktop as shown in the README and run a full order.
Only after these pass should the backend be described as deployed and the MCP integration as
verified on the live link.

## Point the frontend at the hosted backend

- In Lovable: tell the assistant the backend URL; it is stored as `VITE_API_BASE_URL` in
  `.env.production` and the site is republished. (Or create that file yourself with one line:
  `VITE_API_BASE_URL=https://<backend>`.)
- For a quick check without rebuilding: open **Connection settings** in the app's footer and
  paste the URL (saved in that browser only).

## Data and restarts

- Tables are created and the dataset is upserted on every start. Users, carts and orders are
  never dropped.
- The schema has no migrations yet. If you change a model after going live, add the column by
  hand or introduce Alembic first.
