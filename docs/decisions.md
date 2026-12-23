# Decisions and verification record

- T001: PostgreSQL with SQLAlchemy and Alembic; source JSON supplies restaurant and dish attributes verbatim. Integer rupees avoid currency rounding.
- Local DB uses port 54329 and a named volume to reduce conflicts. Docker daemon later became available and the Twiggy service was verified healthy.
- Dataset ignored in Git pending redistribution permission. Download script points to competition archive.
- Python 3.13 is installed. MCP 1.9.4 required Pydantic 2.11.7. An SDK client discovered and invoked a temporary tool at exact `/mcp` after an ASGI path normalization wrapper removed the redirect. This wrapper is confined to `scripts/probe_mcp.py`; T003 must apply the same routing behavior to the authenticated production server.
- Initial Alembic migration uses a frozen PostgreSQL SQL file, so later model edits cannot alter it. Integration tests migrate a disposable schema and ingest twice.
- npm audit found a critical Vite 6.3.5 development-server advisory. Pin raised to 6.4.6; recheck after install.
- AI assistance: implementation generated with Codex. Owner should inspect models, migration, loader and security invariants before committing.
- T002: per-user database row locks serialize cart changes and placement. One cart per restaurant avoids split orders. Order confirmation is a single-use hashed random token bound to cart version, but the future agent must separately verify conversational consent. High-value orders require an additional explicit request flag.
- T002: the dataset has no user geocoordinates, so ETA derives a city center from its restaurant locations and assumes 15 km/h plus five minutes. Opening hours use Asia/Kolkata. These assumptions should be revisited when precise addresses are available.
- T003: pinned official MCP SDK 1.30.0 adds tool output schemas while retaining the existing FastMCP API. Its `/mcp` route works without a slash rewrite. A pure ASGI middleware authenticates every MCP request before SDK handling; request scope carries a verified user ID, not a bearer token. Tool functions call T002 commerce services.
- T003: `POST /api/eval/token` uses a configurable in-process, per-IP rate limit (default 60/hour) to preserve the evaluation contract without a new service. The limit is per worker and resets on restart; single-worker deployment is assumed. Forwarded IP headers are deliberately ignored.
- T003: external MCP clients holding bearer tokens are trusted clients. Confirmation IDs and high-value flags are backend capability checks, not proof of human consent. Genie requires a separate trusted user-confirmation flow in T004.
- T003: MCP transport security keeps DNS rebinding protection enabled. Loopback hosts work locally; deployment must explicitly list its public hostname in `MCP_ALLOWED_HOSTS` and any browser origin in `MCP_ALLOWED_ORIGINS`. Unlisted hosts and origins are rejected.
