"""Run the real Edge workflow against a disposable PostgreSQL schema."""
import os
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path

import httpx
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from backend.app.db import DATABASE_URL

ROOT = Path(__file__).resolve().parents[1]


def main():
    schema = "browser_" + uuid.uuid4().hex
    root = create_engine(DATABASE_URL, connect_args={"connect_timeout": 3})
    with root.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    url = DATABASE_URL + "?options=-csearch_path%3D" + schema
    isolated = create_engine(url, connect_args={"connect_timeout": 3})
    server = None
    try:
        with isolated.connect() as connection:
            cfg = Config(str(ROOT / "backend" / "alembic.ini"))
            cfg.attributes["connection"] = connection
            command.upgrade(cfg, "head")
            connection.commit()
        env = os.environ.copy()
        env["DATABASE_URL"] = url
        env["GROQ_API_KEY"] = ""
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        env["PORT"] = str(port)
        env["MCP_INTERNAL_URL"] = f"http://127.0.0.1:{port}/mcp"
        env["TEST_BASE_URL"] = f"http://127.0.0.1:{port}"
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.run([sys.executable, "-m", "scripts.ingest"], cwd=ROOT, env=env,
                       check=True, capture_output=True, text=True, timeout=60, creationflags=flags)
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", str(port)],
                                  cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
        for _ in range(100):
            if server.poll() is not None:
                raise RuntimeError("Local application exited during startup")
            try:
                if httpx.get(env["TEST_BASE_URL"] + "/health", timeout=1).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.1)
        else:
            raise RuntimeError("Local application did not become healthy")
        result = subprocess.run(["node", "frontend/scripts/browser-test.mjs"], cwd=ROOT, env=env,
                                capture_output=True, text=True, timeout=120, creationflags=flags)
        print(result.stdout.strip())
        if result.returncode:
            print(result.stderr[-2000:])
            raise RuntimeError("Browser workflow failed")
    finally:
        if server is not None:
            server.terminate()
            server.wait(timeout=10)
        isolated.dispose()
        with root.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        root.dispose()


if __name__ == "__main__":
    main()
