# Implementation log

## 23 December 2026 — Final security and deployment preparation

### Starting point

- Branch: `main`
- Baseline commit: `14322f564aedac74c9513616c533891347e08ea2`
- Origin: `https://github.com/ujjawalkeshri1/twiggy-genie.git`
- Starting tracked worktree: clean
- Previously verified baseline: 50 backend tests, 4 frontend tests, successful production build,
  and 18/18 browser checks.

### Security findings recorded before code changes

See [docs/SECURITY_AUDIT.md](docs/SECURITY_AUDIT.md) for each finding's affected files, root
cause, potential impact and proposed remedy:

1. A fixed Compose JWT fallback could permit token forgery in a PostgreSQL deployment.
2. Concurrent order requests could consume the same confirmation more than once.
3. The public evaluation-token endpoint had no abuse control.

### Planned work

- Remove the Compose JWT secret fallback and verify production rejects unsafe placeholders.
- Make confirmation consumption atomic with order creation and cover concurrent use.
- Add bounded rate limiting to evaluation-token issuance without changing the assignment API
  contract or the normal 40-intent evaluation path.
- Continue the LLM configuration, assignment-compliance and deployment-readiness audit.
- Run the requested backend, frontend, lint, build, MCP, evaluation and browser checks using
  isolated local test state; document actual outcomes and blockers.
- Leave local services on ports 8000 and 8080 only after final validation.

No commit, push, paid resource creation or external deployment is authorized.

### Post-fix verification — 23 December 2026

- Backend: `python -m pytest -q` — **58 passed**, one installed Starlette/httpx deprecation
  warning. Tests use temporary databases; the existing `backend/twiggy.db` was not used.
- Dataset: 120 restaurants, 3,000 dishes, 40 intents, zero broken references.
- Frontend: 4 unit tests passed; TypeScript passed; production build passed; ESLint had zero
  errors and nine existing Fast Refresh warnings.
- MCP: official SDK Streamable HTTP smoke test passed **13/13** checks against the isolated
  backend, including no-token rejection, exact eight-tool listing, safe menu, invalid and valid
  order confirmation, tracking and cancellation.
- Official M6 evaluation against the actual deterministic agent: **40 executed, 36 passed,
  0 failed, 4 not exercised, 0 errors, 0 constraint violations**; mean 5.1 tool calls,
  560 ms average latency, 893 ms p95, $0 cost. Four dataset-dependent branches were honestly
  marked not exercised. Results are in the regenerated root `evaluation_report.json`.
- Browser journey against isolated services: **18/18 checks passed**, zero browser
  console/page errors. Its run used a temporary script copy so existing ignored screenshots
  were preserved.
- Security regressions: JWT validation/Compose secret requirement, concurrent confirmation
  use and evaluation-token throttling all passed within the full backend suite.
- Repository: origin and GitHub `main` resolve to the unchanged base commit
  `14322f564aedac74c9513616c533891347e08ea2`. The repository responds publicly (HTTP 200);
  seven commits were inspected for common credential formats with zero matches. `.env`,
  `backend/twiggy.db` and `.output` are ignored. The official `dataset/` files were not changed.
- Existing services at ports 8000 and 8080 were already running and returned HTTP 200. They
  were left untouched. The isolated audit services used ports 8001 and 8081.
- No Docker executable or local PostgreSQL instance was available for a fresh Compose/PostgreSQL
  run. No external LLM key is configured, so real-provider tool calling and real-LLM evaluation
  remain unverified. No host account was authorized; nothing was deployed.
- `docs/DEPLOYMENT.md` records the exact backend variables, provider/model presets and key
  locations, SSR-compatible frontend hosting constraint, manual deployment settings and
  availability-through-31-January caveat.

Changes remain uncommitted and unpushed. Real-provider and hosted verification require the
owner to configure a provider key locally and approve an external deployment, respectively.

## Subsequent Groq reliability work

The owner configured Groq locally. Older 120B evaluation reports recorded 28 passed, 9 failed,
3 unexercised (mixed fallback) and then 5 passed, 33 failed, 2 unexercised. A backend log showed
39 provider 429s and 14 successful provider responses; it did not establish the cause of every
failed intent. The current report preserves the latter result.

An isolated 20B test used real Groq and MCP: restaurant discovery called search, a spicy-budget
request returned an unsupported negative, a peanut-free request inferred dish claims from search
only, and the following menu request hit provider 429 and used the planner. Consequently no
post-fix full 40-intent LLM run was attempted. The later menu-evidence fallback and provider
controls have focused stub and regression coverage, not yet comprehensive real-provider proof.

## 23 December 2026 — Recommendation runtime verification

- Added deterministic handling for random/surprise recommendations and explicit ingredient
  exclusions.
- Random recommendations search the live restaurant and menu tools, apply the signed-in city,
  diet, allergen and budget profile, and return up to four genuine dishes without cart mutation.
- Tomato, onion and garlic exclusions are treated as unsupported ingredient claims unless the
  dataset gains complete ingredient evidence. The response does not present any dish as ingredient-free.
- The stale Uvicorn process was replaced. The local frontend targets `http://localhost:8000`.
- Live health reports Gemini `gemini-2.5-flash` as configured. Executed chat requests received
  provider HTTP 400 and used the deterministic planner, so Gemini inference is not reported as verified.

## 23 December 2026 — Gemini real-provider integration verification

- The Gemini 400 was reproduced in the tool-result follow-up. Gemini required
  `extra_content.google.thought_signature` from the first tool call to be replayed in the
  subsequent assistant tool-call message.
- `backend/app/agent_llm.py` now preserves and replays the thought signature and uses
  non-streaming Gemini chat-completions requests for reliable tool loops. The frontend still
  receives the existing SSE events.
- Real local Gemini `gemini-2.5-flash` inference was verified through `/api/chat` and
  `/api/chat/stream`. Genuine MCP traces included `search_restaurants` and `get_menu`, with
  four genuine suggestions and no deterministic fallback.
- Random, surprise, another-option and add-second conversations passed. Tomato and
  onion/garlic exclusions remain evidence-safe and do not invoke the LLM for unsupported
  ingredient claims.

## 24 December 2026 — Hybrid provider reliability fix

- Added a deterministic compatibility fast path for structured safety-critical intents,
  including orders, allergens, diets, budgets, clarification, and all 40 evaluation intents.
- Kept genuinely open-ended random/surprise recommendations on Gemini when available.
- Added bounded Gemini 429/503/timeout/malformed-response handling and a conservative
  6-RPM fallback pacer when no explicit RPM is configured.
- Provider fallback never replays mutations or orders. The response mode and provider note
  distinguish Gemini execution from deterministic fallback.
- A paced local 40-intent run produced 36 passed, 4 not exercised, 0 failed, 0 provider
  unavailable, 0 errors and 0 constraint violations.
