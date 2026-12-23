# Security audit

## Scope and baseline

Read-only review of the current working tree and deployment configuration on 23 December
2026. The repository was on `main` at `14322f5` (`Complete local integration and verification`)
with a clean tracked worktree before this audit. No secret values were read or included here.

The findings below were verified by the security review. Fixes and regression-test outcomes will
be recorded after implementation and validation.

## Findings before remediation

### SEC-01 — Known JWT secret fallback in Docker Compose

- **Severity:** High
- **Affected files:** `docker-compose.yml`; `backend/app/main.py`; `backend/app/config.py`
- **Root cause:** Compose provided a fixed development JWT secret when `JWT_SECRET` was absent.
  The backend's PostgreSQL startup guard did not recognize that Compose fallback as unsafe.
- **Potential impact:** A public Compose deployment could sign attacker-chosen tokens for known
  user IDs. Protected profiles, carts, chat and orders rely on the bearer token's verified subject.
- **Proposed fix:** Remove the fixed fallback and require an operator-provided JWT secret in
  Compose. Keep production startup validation rejecting known placeholders. Add regression tests
  covering the unsafe Compose configuration and the production startup guard.

### SEC-02 — Confirmation ID can be consumed concurrently

- **Severity:** Medium
- **Affected files:** `backend/app/services.py` (order placement and confirmation consumption)
- **Root cause:** Order placement read the preview's `used` value and later marked it used without
  an atomic conditional update. Concurrent transactions could both pass the read-before-write check.
- **Potential impact:** Two simultaneous requests could place duplicate orders using one preview
  confirmation, bypassing the intended one-time confirmation contract.
- **Proposed fix:** Consume the preview with a conditional database update that succeeds only while
  it remains unused, and commit that consumption atomically with order creation. Add a concurrent
  regression test proving one confirmation can create at most one order.

### SEC-03 — Unrestricted evaluation-token issuance

- **Severity:** Medium
- **Affected files:** `backend/app/api_auth.py` (`POST /api/eval/token`); backend configuration
- **Root cause:** The assignment-compatible endpoint issued a fresh 12-hour bearer identity to
  every unauthenticated caller, with no abuse control.
- **Potential impact:** A public caller could continuously mint identities and exercise protected
  REST, chat, MCP and configured LLM functionality, increasing resource use and creating junk data.
- **Proposed fix:** Preserve the endpoint path, request/response shape and normal assignment
  evaluation flow while adding bounded per-client issuance throttling. Return an explicit
  rate-limit response and test the limit and reset behavior. Do not log or expose credentials.

## Remediation and verification

All three findings were remediated in the working tree and the regression tests were run on
23 December 2026. No secret values were read or included.

| Finding | Remediation | Verification | Remaining limitation |
| --- | --- | --- | --- |
| SEC-01 — known JWT secret fallback in Compose | Removed the fixed Compose fallback; Compose now fails without an explicitly supplied `JWT_SECRET`. PostgreSQL startup rejects known placeholders and secrets shorter than 32 bytes. | Startup-guard and Compose-configuration regressions passed; full backend suite: 58 passed. | Docker is unavailable here, so Compose startup itself was not executed. |
| SEC-02 — concurrent confirmation reuse | Order placement claims the unused, unexpired preview for its owner with a conditional update inside the order transaction. | Concurrent HTTP regression proves one confirmation cannot produce two orders; full backend suite: 58 passed. | Current post-fix suite used isolated SQLite; PostgreSQL was not available for a repeat integration run. |
| SEC-03 — unrestricted evaluation-token issuance | Added a bounded per-client rolling limit of 60 token requests per minute with HTTP 429 and `Retry-After`; kept the assignment request and response contract. | Rate-limit regression passed; isolated 40-intent evaluation and MCP client smoke test completed under quota. | The limiter is process-local and does not coordinate multiple workers or replicas. Use one backend process or add shared ingress/storage limiting before scaling. |

The full post-change checks also passed: 4 frontend unit tests, TypeScript, production build,
13/13 MCP smoke checks and 18/18 browser checks with zero console/page errors. ESLint reported
zero errors and nine pre-existing Fast Refresh warnings. The common-format credential scan
found zero matches in the seven-commit Git history; this is not a guarantee equivalent to a
dedicated secret scanner. `.env` and the local SQLite database are ignored and untracked.

No commit, push, deployment or paid resource was created. The active local application services
on ports 8000 and 8080 were left untouched; audit integration runs used separate ports and an
isolated temporary database.
