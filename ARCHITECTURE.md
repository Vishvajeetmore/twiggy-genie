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

Users contain profile fields and Argon2id password hashes; bearer tokens are opaque and stored as SHA-256 hashes with expiry and revocation. Restaurants and dishes preserve original string IDs and source attributes. Carts have versions and items; orders snapshot item prices. Confirmations store a hash, user, cart, version, expiry and consumption time. PostgreSQL enforces one active cart per user, one order per cart, positive quantities, valid diet values and matching user/cart references. `commerce.py` holds shared deterministic rules and serializes each user's cart and order mutations with a row lock.

Dataset latitude and longitude are restaurant coordinates. No user address coordinates are present, so ETA currently uses the mean restaurant coordinate for the user's city and an assumed 15 km/h speed plus five minutes. This is an estimate, not a delivery promise. `open_hours` is interpreted in Asia/Kolkata, including overnight ranges. Monetary values are integer rupees, matching the source. Ratings and coordinates use fixed precision. Restaurant text is untrusted and must never enter agent instructions as authority.

Remote MCP should use Streamable HTTP at exact `/mcp`, per-request bearer verification, and a stateless transport to accommodate free-host restarts. A local SDK proof uses an unauthenticated temporary tool only in an isolated test app. Production MCP remains T003. The database stores password and token hashes; it stores no plaintext passwords, bearer tokens or real payment details.
