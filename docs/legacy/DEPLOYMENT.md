# Deployment

## Docker Compose

```powershell
docker compose up --build
```

Services:
- API and `/mcp`: `http://localhost:8000`
- Streamlit: `http://localhost:8501`
- PostgreSQL: persistent Docker volume

Set strong `JWT_SECRET` and `DATABASE_URL` values in production.

## Managed production

- Frontend: Render, Railway or Vercel-compatible Python host.
- Backend/MCP: Render/Railway persistent HTTP service.
- Database: managed PostgreSQL.
- HTTPS is mandatory for public MCP clients.
- Set `CORS_ORIGINS` to the exact frontend origin.

No public deployment URL or credential is claimed until the user provides a deployment target and successful live verification.
