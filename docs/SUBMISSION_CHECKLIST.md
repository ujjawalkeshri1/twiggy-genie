# Twiggy Genie submission checklist

Deadline: 27 December 2026. The application and MCP service must remain available through
31 January 2027, subject to the assignment's hosting requirement.

## Deliverables

- [x] GitHub repository: https://github.com/ujjawalkeshri1/twiggy-genie
- [x] Live frontend URL: https://twiggy-genie-food-finder.lovable.app (verified 23 December, see
  [production verification](PRODUCTION_VERIFICATION.md)).
- [x] Backend API: https://twiggy-genie-backend-bdm4.onrender.com, Swagger at `/docs`, MCP at `/mcp`
  (all eight tools verified with the official MCP SDK client).
- [x] [Architecture](../ARCHITECTURE.md) and [requirements traceability](REQUIREMENTS_MATRIX.md).
- [x] [Test evidence and commands](TESTING.md), [security audit](SECURITY_AUDIT.md), and
  [release report](FINAL_REPORT.md).
- [x] Existing [screenshots](screenshots/) show desktop, mobile, menu, checkout and Genie.
- [ ] Demo video: not recorded; script below.
- [x] Fresh [deterministic 40-intent report](evaluation-deterministic-2026-12-23.json):
  36 passed, 0 failed, 4 not exercised, 0 violations. This is not a real-LLM score.
- [ ] Fresh real-LLM 40-intent report: not run. The preserved
  [previous mixed-mode report](../evaluation_report.json) is not a clean real-LLM score.
  An earlier deterministic run reported 36 passed and 4 unexercised. After representative
  real-LLM flows pass, use `EVAL_MODE_REPORTS=1` with a new report path to save separate
  real-LLM, deterministic, mixed/fallback and unclassified results.
- [x] Recommendation runtime fixes were verified locally: 86 backend tests, 6 frontend tests,
  13/13 MCP checks and a successful production build. Random and follow-up suggestions use
  real dataset data; unsupported ingredient exclusions are not misrepresented as verified.
- [ ] Resolve managed Lovable AI gateway configuration and re-test representative real-LLM
  flows. The existing direct Groq trials hit rate limits and unsupported food claims.
- [x] Hosted frontend/API/MCP connection and data persistence across logins verified.
- [ ] Confirm in the Render dashboard that `DATABASE_URL` is PostgreSQL; verify a restart and a
  cold start (not exercised).
- [ ] Evaluation-token endpoint: `POST /api/eval/token` currently returns 404 on the hosted
  backend (`EVAL_TOKEN_ENABLED=false`). Set it to `true` on Render if the evaluator needs it.
- [ ] Obtain explicit approval before committing, pushing, provisioning or deploying.

## Demo video script

1. Introduce the application and show responsive desktop/mobile layouts.
2. Sign in, set dietary restrictions and an allergy, then browse a real restaurant and menu.
3. Ask Genie for food and show the mode label and MCP tool trace; disclose fallback if used.
4. Add an eligible dish, preview the cart, and demonstrate that checkout requires confirmation.
5. Confirm a simulated order, show tracking and, if eligible, cancellation.
6. Show `/health`, the MCP tool list, the honest evaluation status and known limitations.

Only demonstrate flows actually working in the deployed environment. Do not display tokens,
provider keys, private user data or unpublished URLs.

## After approval: Git and deployment

Review the worktree and staged diff, then use a normal non-force push:

```powershell
git status --short
git fetch origin main
git log --oneline --left-right HEAD...origin/main
git diff --stat
# Review all existing tracked changes before staging them.
git add -u
git add -- IMPLEMENTATION_LOG.md backend\tests\test_evaluation_runner.py backend\tests\test_llm_reliability.py backend\tests\test_security_fixes.py docs\SECURITY_AUDIT.md docs\SUBMISSION_CHECKLIST.md docs\evaluation-deterministic-2026-12-23.json
git diff --cached
git diff --cached --stat
git diff --cached --check
git commit -m "Complete release reliability and deployment preparation" -m "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
git merge --no-edit origin/main
git push origin main
```

The remote `main` was one commit ahead (`26d0f1d`, adding `.lovable/north-star/north-star.md`)
when checked on 23 December. Review it again after fetching. Inspect the full staged diff and scan
it for credentials before committing; resolve any merge conflict without discarding either side.
The commit command is a proposal only and has not been run.

Use [deployment instructions](DEPLOYMENT.md): Render/Railway Docker backend from repository
root (`backend/Dockerfile`), persistent PostgreSQL, strong server-side JWT and gateway secrets,
`/health`, and a compatible Lovable/Cloudflare SSR frontend with public `VITE_API_BASE_URL`.
Neither paid infrastructure nor public URLs have been created.
