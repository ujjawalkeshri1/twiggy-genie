# Requirements Traceability

| Requirement ID | Official requirement | Implementation file | Test file | Test command | Actual verification | Status |
|---|---|---|---|---|---|---|
| M0-1 | Inspect official brief and dataset, extract requirements | Pasted text #1 master spec; README/ARCHITECTURE | scripts/validate_dataset.py | `python scripts/validate_dataset.py` | Dataset counts and JSON/CSV consistency verified: 120/3000/40 | Passed |
| M1-1 | Signup, login, profile, secure isolation | backend/app/api_auth.py; models.py; security.py | backend/tests/test_api.py | `pytest -q backend/tests/test_api.py` | 5 targeted tests passed; eval/profile checks passed | Passed |
| M1-2 | Evaluation token endpoint | backend/app/api_auth.py | backend/tests/test_api.py | `pytest -q backend/tests/test_api.py` | Live eval token created and MCP-authenticated | Passed |
| M2-1 | Commerce API, cart, preview, lifecycle | backend/app/api_commerce.py; services.py | backend/tests/test_api.py | `pytest -q backend/tests/test_api.py` | REST original IDs and cart guardrail tests passed | Passed |
| M3-1 | Eight exact MCP tools at /mcp | backend/app/mcp_server.py; main.py | scripts/test_mcp_client.py | `python scripts/test_mcp_client.py` | Real MCP client discovered 8 tools and add/cart/preview/place/track executed | Passed |
| M4-1 | Conversational agent and tool traces | backend/app/agent.py; api_chat.py; mcp_executor.py; frontend/streamlit_app.py | Live `/api/chat` MCP trace test | `POST /api/chat` with bearer token | Live MCP search/menu calls returned visible traces and profile-safe dishes | Passed |
| M5-1 | Server-side diet/allergen/budget guardrails | backend/app/services.py | backend/tests/test_guardrails.py | `pytest -q backend/tests/test_guardrails.py` | Targeted guardrail test passed | Passed |
| M6-1 | Execute official evaluation intents honestly | scripts/run_evaluation.py | scripts/run_evaluation.py | `python scripts/run_evaluation.py` | 40/40 executed, 40 passed, 0 failed | Passed |
| M7-1 | Responsive premium web application | frontend/streamlit_app.py; frontend/public/images; .streamlit/config.toml | Playwright E2E | `python scripts/playwright_e2e.py` | Desktop/mobile, chat, restaurants, menu, cart and preview passed; 0 console errors and 0 failed requests | Passed |
| M8-1 | Docker and deployment docs | backend/Dockerfile; frontend/Dockerfile; docker-compose.yml; docs/DEPLOYMENT.md | Docker smoke test | `docker compose up --build` | Docker config created; Docker executable unavailable in this environment | Blocked |

