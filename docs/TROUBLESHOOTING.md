# Troubleshooting

**The site says "The Twiggy server is not reachable".**
The backend is not running or the address is wrong. Start it (`uvicorn app.main:app --port 8000`
in `backend/`), open `http://localhost:8000/health`, then press Retry. To use a hosted backend,
open Connection settings (footer) or set `VITE_API_BASE_URL`.

**Requests fail with a CORS error in the browser console.**
The frontend's origin is not allowed. Add it to `CORS_ORIGINS` (exact origin, no trailing slash)
or extend `CORS_ORIGIN_REGEX`, then restart the backend.

**PowerShell refuses to run `Activate.ps1`.**
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, then activate again.

**`ModuleNotFoundError: No module named 'app'`.**
Run uvicorn and pytest from the `backend/` folder.

**`ModuleNotFoundError: No module named 'mcp.server.fastmcp'`.**
MCP SDK 2.x is installed. This project uses 1.x: `pip install "mcp>=1.12,<2"`.

**`FileNotFoundError: Official dataset not found`.**
Keep `dataset/` next to `backend/`, or set `DATASET_DIR` to its path.

**Port 8000 is in use.**
Use another port (`--port 8001`) and set `VITE_API_BASE_URL=http://localhost:8001`.

**Signed out unexpectedly / "Your session has expired".**
Tokens last 12 hours, and all tokens become invalid if `JWT_SECRET` changes. Sign in again.

**Everything disappeared after the hosted backend restarted.**
It is running on SQLite. Set `DATABASE_URL` to a PostgreSQL database.

**MCP client gets 401.**
Send `Authorization: Bearer <token>`; get a token from `POST /api/eval/token` or by signing in.

**Genie says "Built-in planner".**
No LLM is configured. Set `LLM_PROVIDER` and `LLM_API_KEY` on the backend and restart. `/health`
shows the active mode.

**An order never reaches Delivered.**
Each step takes `SIMULATOR_STEP_SECONDS` (default 30), so about two minutes in total.

**Adding a dish fails with "incompatible restaurant items".**
A cart holds one restaurant's dishes. Empty the cart first.

**Tests fail with "address already in use" or hang.**
Stop other uvicorn processes; the tests choose free ports but need to start two servers.
