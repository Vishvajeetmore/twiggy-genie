# Free public deployment and setup

The current public service is [Twiggy Genie](https://twiggy-genie-qzoc.onrender.com/) on Render Free. [Health](https://twiggy-genie-qzoc.onrender.com/health) and exact [MCP](https://twiggy-genie-qzoc.onrender.com/mcp) share the same origin. The deployed commit is `6f7e27b`; local TG-T006A/TG-T006B changes are not deployed. The service runs FastAPI, the built React app, and `/mcp`; Neon Free stores PostgreSQL data and Groq supplies the free-tier model. The Docker image excludes `.env`, API keys, raw data, and local artifacts. Render's filesystem is temporary, so the official dataset was imported into Neon from the owner's authorized local copy. No dataset archive or JSON is committed or served for download.

The official dataset README instructs participants to seed the Commerce API but contains no redistribution license. Raw files remain excluded from Git. The owner should confirm that competition terms permit continued public demo use of the seeded data; if unclear, obtain organizer permission. Do not substitute synthetic records for the required official IDs.

## Owner setup or recovery after review

1. Open [Neon Console](https://console.neon.tech/), choose **Create project**, and keep the **Free** plan. Pick a region near the Render service. Choose the default branch and database, then click **Connect** and copy its PostgreSQL connection string. Do not put it in Git, Render build arguments, or chat. Keep `sslmode=require` in the URL.
2. On the owner's computer, use the existing ignored `data/twiggy_genie_v1` directory. In PowerShell at the repository root, enter the Neon URL without echoing it or storing it in shell history:

   ```powershell
   $secret = Read-Host "Neon DATABASE_URL" -AsSecureString
   $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
   try { $env:DATABASE_URL = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer) }
   finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer) }
   .\.venv\Scripts\python -m alembic -c backend/alembic.ini upgrade head
   .\.venv\Scripts\python -m scripts.ingest
   .\.venv\Scripts\python -m scripts.ingest
   .\.venv\Scripts\python -m scripts.verify_seed
   Remove-Item Env:DATABASE_URL
   ```

   These commands must finish successfully before public testing. They copy data to Neon once; subsequent hosting does not require the owner's computer or Docker. The loader preserves source IDs and skips existing IDs on a repeat run.
3. For a fresh deployment, open [Render Dashboard](https://dashboard.render.com/), click **New** → **Web Service** → **Connect a repository**, select `Vishvajeetmore/twiggy-genie` on `main`, and select **Docker** with the repository-root `Dockerfile`. Choose the **Free** instance. Leave Root Directory blank and Docker Command blank; the Dockerfile builds React and starts FastAPI. Set **Health Check Path** to `/health`. No paid database, disk, or extra service is required.
4. In Render's **Environment** settings, add `DATABASE_URL` (the Neon connection string) and `GROQ_API_KEY` (the existing Groq key) as secrets. Set `GROQ_MODEL=openai/gpt-oss-20b`. After Render assigns the public `https://<service>.onrender.com` URL, set `MCP_ALLOWED_HOSTS=<service>.onrender.com` with no scheme or path. Leave `MCP_ALLOWED_ORIGINS` unset for native MCP clients; set it only to an explicitly trusted HTTPS origin if a browser MCP client needs one. `MCP_INTERNAL_URL` and `PORT` need no manual setting. The site, REST API and MCP endpoint share the same HTTPS origin; no cross-origin browser API access is needed.
5. Deploy the reviewed commit. The Docker start command runs the idempotent Alembic migration before starting one Uvicorn worker on `0.0.0.0:$PORT`. Check Render logs without copying secrets. Public routes are `https://<service>.onrender.com/`, `/health`, and exact `/mcp`.

## Limits and verification gate

Render Free sleeps after 15 minutes idle and can take about a minute to wake. Its filesystem is ephemeral, and its monthly instance, build and outbound-transfer allowances must be monitored with spending disabled. Neon Free scales to zero after 5 minutes idle and has compute, storage and transfer caps. Groq free limits are account-specific; its 429 response is shown to users with a retry delay when available.

The live website, `/health`, signup/login, genuine streaming chat, cart confirmation, tracking/cancellation, eval-token contract, user isolation and a real remote MCP SDK client at exact `/mcp` passed TG-T005E/TG-T006A checks. The TG-T006A order-panel fix remains local; verify it publicly only after an approved deployment. The [original 40-intent evaluation](../reports/evaluation-t006a.md) and [failure review](../reports/evaluation-t006b.md) record the measured limitations.

## Current public MCP host setting

For `https://twiggy-genie-qzoc.onrender.com/mcp`, the working `MCP_ALLOWED_HOSTS` value is exactly `twiggy-genie-qzoc.onrender.com` (no `https://`, slash, quotes, or wildcard). The MCP SDK compares the incoming `Host` header with this value exactly. Keep `MCP_ALLOWED_ORIGINS` empty for native SDK clients; if a browser MCP client is required, set only its exact trusted HTTPS origin. After any configuration change, check the deploy timestamp and test an authenticated SDK client at exact `/mcp`. A `421 Invalid Host header` means the active configuration does not allow that hostname.
