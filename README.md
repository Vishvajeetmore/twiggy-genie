# Twiggy Genie

Competition prototype for ordering simulated food through an authenticated MCP server and a Genie web app. Orders do not charge money or arrange delivery.

**Live:** [website](https://twiggy-genie-qzoc.onrender.com/) · [health](https://twiggy-genie-qzoc.onrender.com/health) · [MCP Streamable HTTP](https://twiggy-genie-qzoc.onrender.com/mcp). The live deployment is commit `6f7e27b`; the local TG-T006A/TG-T006B fixes remain uncommitted and undeployed. Free hosting can take time to wake after inactivity.

Architecture: [ARCHITECTURE.md](ARCHITECTURE.md). External assistant setup and tool contracts: [docs/mcp.md](docs/mcp.md). Hosting and dataset setup: [docs/deployment.md](docs/deployment.md).

## Stack and setup

Python 3.13, FastAPI, SQLAlchemy, Alembic, PostgreSQL, official MCP Python SDK, React, TypeScript, Vite.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r backend/requirements.txt
Copy-Item .env.example .env
docker compose up -d db
.\.venv\Scripts\python -m alembic -c backend/alembic.ini upgrade head
.\.venv\Scripts\python -m scripts.ingest
.\.venv\Scripts\python -m uvicorn backend.app.main:app --reload
```

In another terminal: `cd frontend; npm install; npm run dev`. Open `http://127.0.0.1:5173`. Production build: `npm run build`; FastAPI serves the built site at `http://127.0.0.1:8000`.

`DATABASE_URL` selects PostgreSQL. Set `GROQ_API_KEY` in the server environment to enable Genie. The default Groq model is `openai/gpt-oss-20b`; `GROQ_MODEL` can select another model with tool calling. `MCP_INTERNAL_URL` defaults to the local application port for agent tool calls. Keep the key on the server. The Docker database binds only to localhost port 54329. Change the local password before exposing it beyond localhost.

The backend reads `.env` from the project root on startup, without overriding existing environment variables. With a Groq key available, run `.\.venv\Scripts\python -m scripts.probe_groq` to check one genuine tool-call request. Keep `.env` and keys out of Git.

Download the official dataset with `.\.venv\Scripts\python -m scripts.download_dataset` if `data/twiggy_genie_v1` is absent. Raw files are excluded from Git because redistribution permission is unclear.

## Status

Implemented: health endpoint, relational schema and migrations, dataset loader, authentication, profiles, restaurant search, menus, carts, simulated orders, 11 authenticated MCP tools, a bounded Genie tool loop and a responsive website. The deployed version passed live MCP SDK and AI journey checks. The original 40-case live evaluation scored **31/40 (77.5%) under a mechanical proxy rubric**, with nine recorded failures; see the [original results](reports/evaluation-t006a.md) and [TG-T006B review](reports/evaluation-t006b.md). This is not a competition judge score.

Genie streams text, tool activity, cart state and a server-created preview through `POST /api/genie/chat`. The LLM can search and edit carts through MCP; it cannot call preview or placement. The server sends the preview only to the website. The Confirm button calls `POST /api/genie/confirm` with an explicit approval field and the confirmation ID. The commerce service still checks the user, cart version, expiry, availability and budget. Orders above ₹2,000 require an additional checkbox. Conversational history is kept per user in memory for the current server process and is lost on restart.

Run `.\.venv\Scripts\python -m pytest -q backend/tests` for backend tests and `.\.venv\Scripts\python -m scripts.browser_smoke` for the real desktop and mobile Edge workflow. The browser workflow creates and removes a disposable PostgreSQL schema and requires Microsoft Edge and `npm install` in `frontend/`.

## REST API

All `/api` routes except signup, login and eval token require `Authorization: Bearer <token>`. Tokens expire after 24 hours; logout revokes the presented token. Signup accepts email, password (12–256 characters), city, diet, allergens, optional address and budget. Eval tokens accept exactly `diet`, `allergens`, `city`, `budget` and return only `token`.

| Method and path | Purpose |
|---|---|
| `POST /api/auth/signup`, `POST /api/auth/login`, `POST /api/auth/logout` | Account and token actions |
| `POST /api/eval/token`, `GET /api/profile`, `PUT /api/profile` | Isolated evaluation token and current profile; full profile update |
| `GET /api/restaurants`, `GET /api/restaurants/{id}/menu` | Filtered restaurants and safe menu |
| `GET /api/cart`, `POST /api/cart/items` | View or add; add body is `{"dish_id":"D0001","quantity":1}` |
| `PATCH /api/cart/items/{dish_id}`, `DELETE /api/cart/items/{dish_id}` | Change quantity or remove |
| `PUT /api/cart/items/{dish_id}` | Replace using `{"dish_id":"D0005","quantity":1}` |
| `POST /api/orders/preview`, `POST /api/orders` | Preview returns a 10-minute confirmation ID; place sends it as `confirmation_id` |
| `GET /api/orders/latest`, `GET /api/orders/{id}`, `POST /api/orders/{id}/cancel` | Restore the latest relevant owned order (local candidate), track or cancel |

For totals above ₹2,000, place also requires `"confirm_high_value": true`. This flag is a backend guard, not proof of human consent. Genie cannot call placement; its web confirmation button is the trusted application flow. External MCP clients must obtain their own user's consent. The full OpenAPI contract is at `/docs` when the app runs.

ETA is an estimate: travel uses the mean official restaurant coordinate for the user's city, 15 km/h and a five-minute allowance, plus dish preparation time. The dataset lacks user address coordinates. Opening hours are interpreted in `Asia/Kolkata` and combined with `is_open`. One cart may contain items from one restaurant. A user's default budget is a hard ceiling on that cart. Simulated order status advances one stage per minute when read; cancellation is allowed before dispatch.

## Competition submission notes

The [official rules](https://acciojob.com/aiopen/rules) call for a public repository, a live link, and three lines describing the build by **26 December 2026, 11:59 PM IST**; this project has an earlier owner deadline of **5 PM IST**. The live link must remain available until **31 January 2027**. AI assistance is allowed, and the owner should explain where it helped and how its output was checked during the 15–20 minute walkthrough. This repository was developed by the solo owner with AI coding assistance; the owner must review and understand the code, tests and evaluation before submission. No submission has been made by this update.

Known limits: Groq free-tier quotas and Render/Neon cold starts can interrupt requests; chat history is in process and clears on restart; ETA and order progression are simulated; external MCP clients are responsible for obtaining human consent; and the official dataset's redistribution permission remains unclear, so its raw files are not committed. The local order-panel persistence fix needs owner review and deployment before it can be claimed on the live site.
