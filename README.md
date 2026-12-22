# Twiggy Genie

Competition prototype for ordering simulated food through an authenticated MCP server and an AI web app. TG-T001 establishes the data and development foundation only.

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

In another terminal: `cd frontend; npm install; npm run dev`. Production build: `npm run build`.

`DATABASE_URL` selects PostgreSQL. `GROQ_API_KEY` is reserved for the future agent and is unused. The Docker database binds only to localhost port 54329. Change the local password before exposing it beyond localhost.

Download the official dataset with `.\.venv\Scripts\python -m scripts.download_dataset` if `data/twiggy_genie_v1` is absent. Raw files are excluded from Git because redistribution permission is unclear.

## Status

Implemented: health endpoint, relational schema, migration, dataset loader, frontend shell. Auth, commerce operations, production MCP, agent and evaluations are future checkpoints. No simulated order flow exists yet.
