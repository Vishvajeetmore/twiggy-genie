# Free public deployment preparation

The planned service is one Render Free Docker web service serving FastAPI, the built React app, and `/mcp`. Neon Free stores PostgreSQL data; Groq supplies the existing free-tier model. The Docker image excludes `.env`, API keys, raw data, and local artifacts. Render's filesystem is temporary, so the official dataset is imported into Neon once from the owner's authorized local copy. No dataset archive or JSON is committed or served for download.

The official dataset README instructs participants to seed the Commerce API but contains no redistribution license. Before importing it into a hosted database or exposing it through a public demo, the owner must confirm that the competition terms allow that use. If they do not, obtain permission from the organizer; do not substitute synthetic records for the required official IDs.

## Owner setup after review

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
3. After approving and publishing the deployment files, open [Render Dashboard](https://dashboard.render.com/), click **New** → **Web Service** → **Connect a repository**, select `Vishvajeetmore/twiggy-genie` on `main`, and select **Docker** with the repository-root `Dockerfile`. Choose the **Free** instance. Leave Root Directory blank and Docker Command blank; the Dockerfile builds React and starts FastAPI. Set **Health Check Path** to `/health`. No paid database, disk, or extra service is required.
4. In Render's **Environment** settings, add `DATABASE_URL` (the Neon connection string) and `GROQ_API_KEY` (the existing Groq key) as secrets. Set `GROQ_MODEL=openai/gpt-oss-20b`. After Render assigns the public `https://<service>.onrender.com` URL, set `MCP_ALLOWED_HOSTS=<service>.onrender.com` with no scheme or path. Leave `MCP_ALLOWED_ORIGINS` unset for native MCP clients; set it only to an explicitly trusted HTTPS origin if a browser MCP client needs one. `MCP_INTERNAL_URL` and `PORT` need no manual setting. The site, REST API and MCP endpoint share the same HTTPS origin; no cross-origin browser API access is needed.
5. Deploy the reviewed commit. The Docker start command runs the idempotent Alembic migration before starting one Uvicorn worker on `0.0.0.0:$PORT`. Check Render logs without copying secrets. Public routes are `https://<service>.onrender.com/`, `/health`, and exact `/mcp`.

## Limits and verification gate

Render Free sleeps after 15 minutes idle and can take about a minute to wake. Its filesystem is ephemeral, and its monthly instance, build and outbound-transfer allowances must be monitored with spending disabled. Neon Free scales to zero after 5 minutes idle and has compute, storage and transfer caps. Groq free limits are account-specific; its 429 response is shown to users with a retry delay when available.

After the owner has published and configured the service, verify the public website, `/health`, database counts, signup/login, genuine streaming chat, cart confirmation, tracking/cancellation, eval-token contract, user isolation and a real remote MCP SDK client at exact `/mcp`. Do not claim these checks passed before a public URL exists.

## Current public MCP host setting

For `https://twiggy-genie-qzoc.onrender.com/mcp`, open **Render Dashboard → twiggy-genie-qzoc → Environment** and set `MCP_ALLOWED_HOSTS` to exactly `twiggy-genie-qzoc.onrender.com` (no `https://`, slash, quotes, or wildcard). Save the environment and deploy the reviewed version. The MCP SDK compares the incoming `Host` header with this value exactly. Keep `MCP_ALLOWED_ORIGINS` empty for native SDK clients; if a browser MCP client is required, set only its exact trusted HTTPS origin. After deployment, check the deploy timestamp and test an authenticated SDK client at the exact `/mcp` path. A `421 Invalid Host header` means the active configuration still does not allow that hostname.
