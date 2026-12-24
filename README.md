# Twiggy Genie

Competition prototype for ordering simulated food through an authenticated MCP server and a Genie web app.

Free public deployment preparation and owner setup: [docs/deployment.md](docs/deployment.md).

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

The backend reads `.env` from the project root on startup, without overriding existing environment variables. With a Groq key available, run `.\.venv\Scripts\python -m scripts.probe_groq` to check one genuine tool-call request. No key is configured in this checkout, so this check has not run. The website streams a clear configuration error until a key is supplied.

Download the official dataset with `.\.venv\Scripts\python -m scripts.download_dataset` if `data/twiggy_genie_v1` is absent. Raw files are excluded from Git because redistribution permission is unclear.

## Status

Implemented: health endpoint, relational schema and migrations, dataset loader, authentication, profile reads, restaurant search, menus, carts, simulated orders, authenticated MCP tools, a bounded Genie tool loop and a responsive website. Real LLM verification needs a Groq key. Full evaluation and deployment are future checkpoints. See [MCP client setup and tool contracts](docs/mcp.md).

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
| `GET /api/orders/{id}`, `POST /api/orders/{id}/cancel` | Track or cancel |

For totals above ₹2,000, place also requires `"confirm_high_value": true`. This flag is a backend guard, not proof of human consent. The future agent must obtain explicit consent before calling place. The full OpenAPI contract is at `/docs` when the app runs.

ETA is an estimate: travel uses the mean official restaurant coordinate for the user's city, 15 km/h and a five-minute allowance, plus dish preparation time. The dataset lacks user address coordinates. Opening hours are interpreted in `Asia/Kolkata` and combined with `is_open`. One cart may contain items from one restaurant. A user's default budget is a hard ceiling on that cart. Simulated order status advances one stage per minute when read; cancellation is allowed before dispatch.
