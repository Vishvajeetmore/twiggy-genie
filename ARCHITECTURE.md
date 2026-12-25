# Architecture

```mermaid
flowchart LR
  UI[React UI] --> API[FastAPI]
  API --> Agent[Genie tool loop]
  Agent --> Groq[Groq chat API]
  Agent --> MCP[MCP at /mcp]
  MCP --> Service[Commerce services]
  API --> Service
  Service --> DB[(PostgreSQL)]
```

One deployed ASGI application serves the built React frontend, REST API and official SDK MCP transport. FastAPI runs on Render Free; Neon hosts PostgreSQL; Groq supplies the free-tier LLM. The live site is `https://twiggy-genie-qzoc.onrender.com/` and MCP is at exact `/mcp`. `commerce.py` holds shared validation and transactions for REST and MCP.

Users contain profile fields and Argon2id password hashes; bearer tokens are opaque and stored as SHA-256 hashes with expiry and revocation. Restaurants and dishes preserve original string IDs and source attributes. Carts have versions and items; orders snapshot item prices. Confirmations store a hash, user, cart, version, expiry and consumption time. PostgreSQL enforces one active cart per user, one order per cart, positive quantities, valid diet values and matching user/cart references. `commerce.py` holds shared deterministic rules and serializes each user's cart and order mutations with a row lock.

Dataset latitude and longitude are restaurant coordinates. No user address coordinates are present, so ETA currently uses the mean restaurant coordinate for the user's city and an assumed 15 km/h speed plus five minutes. This is an estimate, not a delivery promise. `open_hours` is interpreted in Asia/Kolkata, including overnight ranges. Monetary values are integer rupees, matching the source. Ratings and coordinates use fixed precision. Restaurant text is untrusted and must never enter agent instructions as authority.

Production MCP uses the official Python SDK's stateless Streamable HTTP transport at exact `/mcp`. ASGI middleware verifies the bearer token on every MCP request and stores only the verified user ID in the request scope. Tool functions read that identity from the SDK request context and call shared commerce services. The temporary unauthenticated probe remains isolated under `scripts/` and is never mounted in the application. An external assistant with a user's token can request placement; the backend checks confirmation capability but cannot verify conversational consent. Genie has a separate web confirmation route. The database stores password and token hashes; it stores no plaintext passwords, bearer tokens or real payment details.

Genie makes bounded streaming chat-completion calls to Groq. It passes MCP input schemas for search, cart editing and tracking, then invokes requested tools through the authenticated local MCP endpoint. It never sends the user bearer token to Groq. Tool results are untrusted data; deterministic commerce code enforces restrictions. When the user asks to check out, the server obtains a cart and preview and streams the preview to the website. The website's Confirm button calls `/api/genie/confirm`; the LLM has no preview or placement tool in its allowed set. Backend confirmation ownership, expiry, cart version, budget and availability checks remain authoritative. The web confirmation is a UI trust boundary, while an external MCP client remains responsible for its own user's consent. Per-user chat history and locks are in process, so a restart clears conversation context. The local TG-T006A candidate also restores an owned order on reload through `GET /api/orders/latest`; this route is not yet deployed.
