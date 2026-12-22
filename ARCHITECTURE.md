# Architecture

```mermaid
flowchart LR
  UI[React UI] --> API[FastAPI]
  Agent[Genie agent] --> MCP[MCP at /mcp]
  MCP --> Service[Commerce services]
  API --> Service
  Service --> DB[(PostgreSQL)]
```

One ASGI deployment will serve the frontend, REST API and official SDK MCP transport. Services will hold validation and transactions so REST and MCP share the same rules. The current ASGI app only has `/health`; MCP is feasibility work, not enabled in production.

Users contain profile fields; auth tokens store hashes and expiry. Restaurants and dishes preserve original string IDs and source attributes. Carts have versions and items; orders snapshot item prices. Confirmations store a hash, user, cart, version, expiry and consumption time. PostgreSQL enforces one active cart per user and one order per cart. Application services must enforce ownership, diet, allergens, budget, restaurant availability and atomic confirmation consumption at T002/T003.

Dataset latitude and longitude are restaurant coordinates. No user address coordinates are present, so ETA will require geocoding or an explicit user coordinate at a later checkpoint. Dataset `open_hours` is stored as given; service code must define timezone and overnight behavior. Monetary values are integer rupees, matching the source. Ratings and coordinates use fixed precision. Restaurant text is untrusted and must never enter agent instructions as authority.

Remote MCP should use Streamable HTTP at exact `/mcp`, per-request bearer verification, and a stateless transport to accommodate free-host restarts. A local SDK proof may use an unauthenticated temporary tool only in an isolated test app. Password hashing and token generation are deferred to T002. No credentials or real payments are stored.
