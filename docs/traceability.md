# Checkpoint traceability

| Requirement | Artifact | Verification |
|---|---|
| Health | `backend/app/main.py` | HTTP GET `/health` |
| Relational schema | models and migration | Alembic upgrade, table inspection |
| Dataset source and IDs | `scripts/ingest.py` | count, sampled IDs, rerun |
| Frontend foundation | `frontend/` | `npm run build` |
| MCP transport | T001 probe, then T003 production | real client discovery and call |
| Auth, commerce, guardrails | T002–T003 | future integration tests |
| Agent, UI, evals | T004–T005 | future end-to-end tests |
