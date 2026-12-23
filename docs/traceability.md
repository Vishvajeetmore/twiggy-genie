# Checkpoint traceability

| Requirement | Artifact | Verification |
|---|---|
| Health | `backend/app/main.py` | HTTP GET `/health` |
| Relational schema | models and migration | Alembic upgrade, table inspection |
| Dataset source and IDs | `scripts/ingest.py` | count, sampled IDs, rerun |
| Frontend foundation | `frontend/` | `npm run build` |
| MCP transport | T001 probe, then T003 production | real client discovery and call |
| Auth, profile, eval token | `backend/app/auth.py`, REST routes | signup/login/token tests |
| Commerce and guardrails | `backend/app/commerce.py`, migration 0002 | isolated PostgreSQL API tests |
| Production MCP authentication and 11 tools | `backend/app/mcp_server.py` | real HTTP SDK client, isolated DB tests |
| Eval token abuse protection | `backend/app/rate_limit.py` | 429 contract test |
| Genie tool loop and consent | `backend/app/genie.py`, `/api/genie/*` | mocked provider tests with PostgreSQL |
| Website | `frontend/src/`, `scripts/browser_smoke.py` | Edge desktop and mobile workflow |
| Real LLM and evaluations | T004 key check, T005 evaluation | blocked without configured provider key |
