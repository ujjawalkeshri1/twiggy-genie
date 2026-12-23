<!-- LOVABLE:BEGIN -->
> [!IMPORTANT]
> This project is connected to [Lovable](https://lovable.dev). Avoid rewriting
> published git history — force pushing, or rebasing/amending/squashing commits
> that are already pushed — as it rewrites history on Lovable's side and the
> user will likely lose their project history.
>
> Commits you push to the connected branch sync back to Lovable and show up in
> the editor, so keep the branch in a working state.

## What Lovable manages

Rules outside this block are the project's own. Change the pieces below in
Lovable, not by hand. With the [Lovable MCP](https://mcp.lovable.dev)
connected, `send_message` asks Lovable to do it; otherwise ask the user to
use the editor.

- **Database.** Do not add or edit `supabase/migrations/` or `drizzle/`.
  Ask Lovable to change the schema.
- **Generated files.** Do not edit a file whose header says it is automatically
  generated.
- **AI gateway.** Keep model calls on Lovable's gateway, and keep
  `LOVABLE_API_KEY` out of browser code.
- **Connectors.** Lovable provides native connectors. `list_connectors` shows
  which are enabled; `get_connector_setup_url` only returns the dashboard link. When a
  connector is enabled, calls go through the connector gateway and need
  `LOVABLE_API_KEY`. When Lovable does not provide one, users can bring their
  own key and store it in Secrets.
- **Secrets.** Lovable manages them. Do not put secret values in the repo.
<!-- LOVABLE:END -->

## Project rules

- Model calls for the Genie agent are made only by the FastAPI backend in `backend/`, using an externally configured provider (`LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL` in the backend environment) with the deterministic planner as fallback. The "AI gateway" line in the Lovable-managed block applies only to Lovable-hosted code using `LOVABLE_API_KEY`, which this project does not have. Why: the user approved an independent backend with their own Gemini key; no gateway proxy, and no provider key in the frontend or the repository.

- The backend is the Python FastAPI app in `backend/`, hosted separately; the frontend calls it through `src/lib/api.ts` using `VITE_API_BASE_URL`. Why: the user chose to keep the existing Python backend, MCP server and database rather than move to Lovable Cloud.
- Do not enable Lovable Cloud, add server functions for commerce data, or add an MCP server in the frontend. Why: one source of truth; the MCP endpoint is `backend/app/mcp_server.py` at `/mcp`.
- Business rules (diet, allergens, budget, confirmation ids, ownership) live only in `backend/app/services.py`; REST, MCP and the agent call it. Why: no alternate path may bypass a rule.
- Pages load data in the browser with the TanStack Query hooks in `src/lib/queries.ts` (no route loaders). Why: the session token and backend address are browser state and the backend is on another origin.
- Never render hardcoded restaurants, dishes, prices or ratings; show a loading, empty or error state instead. Why: user requirement.
- Images under `public/images/food/` stay in the repository (not CDN asset pointers). Why: the project must run from a plain clone on the user's laptop.
- `dataset/` is the official dataset and must not be edited; MCP tool names and required parameters must not change. Why: the assignment's automated tests depend on them.
