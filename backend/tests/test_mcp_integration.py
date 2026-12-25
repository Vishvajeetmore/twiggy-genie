"""Real HTTP MCP client against the production ASGI app and an isolated database."""
import asyncio
import hashlib
import socket
import uuid
from contextlib import asynccontextmanager

import httpx
import pytest
import uvicorn
from alembic import command
from alembic.config import Config
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from backend.app import auth, commerce
from backend.app import rate_limit
from backend.app.mcp_server import mcp
from backend.app.db import DATABASE_URL
from backend.app.main import app
from scripts import ingest


@pytest.fixture
def database(monkeypatch):
    schema = "test_" + uuid.uuid4().hex
    root = create_engine(DATABASE_URL, connect_args={"connect_timeout": 3})
    with root.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    isolated = create_engine(DATABASE_URL, connect_args={"connect_timeout": 3, "options": f"-csearch_path={schema}"})
    try:
        with isolated.connect() as connection:
            cfg = Config("backend/alembic.ini")
            cfg.attributes["connection"] = connection
            command.upgrade(cfg, "head")
            connection.commit()
        factory = sessionmaker(bind=isolated)
        monkeypatch.setattr(auth, "SessionLocal", factory)
        monkeypatch.setattr(ingest, "SessionLocal", factory)
        monkeypatch.setattr(commerce, "is_open", lambda restaurant, at=None: bool(restaurant.is_open))
        ingest.load()
        yield factory
    finally:
        isolated.dispose()
        with root.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        root.dispose()


async def run_server(operation):
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen()
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", lifespan="on"))
    task = asyncio.create_task(server.serve(sockets=[sock]))
    try:
        for _ in range(100):
            if server.started:
                break
            await asyncio.sleep(0.05)
        assert server.started
        await operation(f"http://127.0.0.1:{port}")
    finally:
        server.should_exit = True
        await task


async def token(http, **overrides):
    profile = {"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 5000, **overrides}
    response = await http.post("/api/eval/token", json=profile)
    assert response.status_code == 200, response.text
    return response.json()["token"]


async def call(client, name, args=None):
    result = await client.call_tool(name, args or {})
    assert not result.isError, f"{name}: {result.content}"
    return result.structuredContent


@asynccontextmanager
async def connect(base, bearer):
    async with httpx.AsyncClient(headers={"Authorization": "Bearer " + bearer}) as http:
        async with streamable_http_client(base + "/mcp", http_client=http) as streams:
            yield streams


def test_mcp_authenticated_journey(database, monkeypatch):
    async def scenario(base):
        async with httpx.AsyncClient(base_url=base, follow_redirects=False) as http:
            assert (await http.post("/mcp", json={})).status_code == 401
            bearer = await token(http)
            another = await token(http)
            assert bearer != another
            first_profile = (await http.get("/api/profile", headers={"Authorization": "Bearer " + bearer})).json()
            second_profile = (await http.get("/api/profile", headers={"Authorization": "Bearer " + another})).json()
            assert first_profile["id"] != second_profile["id"]
            assert (await http.post("/mcp", headers={"Authorization": "Bearer " + bearer}, json={})).status_code != 307
            public_host = "twiggy-genie-qzoc.onrender.com"
            security = mcp.settings.transport_security
            monkeypatch.setattr(security, "allowed_hosts", [*security.allowed_hosts, public_host])
            assert (await http.post("/mcp", headers={"Authorization": "Bearer " + bearer,
                                                     "Host": public_host}, json={})).status_code not in (307, 421)
            assert (await http.post("/mcp", headers={"Authorization": "Bearer " + bearer, "Host": "attacker.example"}, json={})).status_code == 421
            assert (await http.post("/mcp", headers={"Authorization": "Bearer " + bearer, "Origin": "https://attacker.example"}, json={})).status_code == 403
            monkeypatch.setattr(security, "allowed_origins", [*security.allowed_origins, "https://" + public_host])
            assert (await http.post("/mcp", headers={"Authorization": "Bearer " + bearer,
                                                     "Host": public_host, "Origin": "https://" + public_host}, json={})).status_code != 403
            async with connect(base, bearer) as (read, write, _):
                async with ClientSession(read, write) as client:
                    await client.initialize()
                    listed = await client.list_tools()
                    names = {tool.name for tool in listed.tools}
                    assert {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order", "track_order", "cancel_order"} <= names
                    assert {"update_cart_quantity", "remove_from_cart", "replace_cart_item"} <= names
                    assert all(tool.inputSchema and tool.outputSchema for tool in listed.tools)
                    matches = await call(client, "search_restaurants", {"city": "Bengaluru", "max_price": 400})
                    assert any(row["id"] == "R001" for row in matches["result"])
                    menu = await call(client, "get_menu", {"restaurant_id": "R001"})
                    assert any(dish["id"] == "D0001" for dish in menu["dishes"])
                    cart = await call(client, "add_to_cart", {"dish_id": "D0001", "quantity": 1})
                    assert cart["total"] == 343
                    assert (await call(client, "view_cart"))["cart_id"] == cart["cart_id"]
                    preview = await call(client, "preview_order")
                    placed = await call(client, "place_order", {"confirmation_id": preview["confirmation_id"]})
                    assert placed["total"] == 343
                    assert (await call(client, "track_order", {"order_id": placed["id"]}))["id"] == placed["id"]
                    assert (await call(client, "cancel_order", {"order_id": placed["id"]}))["status"] == "CANCELLED"
    async def combined(base):
        await scenario(base)
        await security_scenario(base, database)
        await high_value_scenario(base, database)
        await rate_scenario(base, monkeypatch)

    asyncio.run(run_server(combined))


async def security_scenario(base, database):
    async def scenario(base):
        async with httpx.AsyncClient(base_url=base, follow_redirects=False) as http:
            bearer = await token(http)
            other = await token(http)
            limited = await token(http, budget=300, allergens=["peanut"])
            assert (await http.post("/mcp", headers={"Authorization": "Bearer invalid"}, json={})).status_code == 401
            async with connect(base, limited) as (read, write, _):
                async with ClientSession(read, write) as client:
                    await client.initialize()
                    for args in ({"dish_id": "D0002", "quantity": 1}, {"dish_id": "D0010", "quantity": 1},
                                 {"dish_id": "D0001", "quantity": 1}, {"dish_id": "D0005", "quantity": 0}):
                        result = await client.call_tool("add_to_cart", args)
                        assert result.isError
                        assert limited not in str(result)
            async with connect(base, bearer) as (read, write, _):
                async with ClientSession(read, write) as owner:
                    await owner.initialize()
                    assert (await owner.call_tool("place_order", {"confirmation_id": "missing"})).isError
                    with database.begin() as session:
                        session.execute(text("UPDATE restaurants SET is_open=false WHERE id='R001'"))
                    assert (await owner.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})).isError
                    with database.begin() as session:
                        session.execute(text("UPDATE restaurants SET is_open=true WHERE id='R001'"))
                    await call(owner, "add_to_cart", {"dish_id": "D0001", "quantity": 1})
                    stale = (await call(owner, "preview_order"))["confirmation_id"]
                    await call(owner, "update_cart_quantity", {"dish_id": "D0001", "quantity": 2})
                    assert (await owner.call_tool("place_order", {"confirmation_id": stale})).isError
                    await call(owner, "replace_cart_item", {"old_dish_id": "D0001", "new_dish_id": "D0005", "quantity": 1})
                    preview = (await call(owner, "preview_order"))["confirmation_id"]
                    async with connect(base, other) as (read2, write2, _):
                        async with ClientSession(read2, write2) as foreign:
                            await foreign.initialize()
                            assert (await call(foreign, "view_cart"))["items"] == []
                            assert (await foreign.call_tool("place_order", {"confirmation_id": preview})).isError
                    with database.begin() as session:
                        session.execute(text("UPDATE order_confirmations SET expires_at=now()-interval '1 second' WHERE id_hash=:hash"),
                                        {"hash": hashlib.sha256(preview.encode()).hexdigest()})
                    assert (await owner.call_tool("place_order", {"confirmation_id": preview})).isError
                    current = (await call(owner, "preview_order"))["confirmation_id"]
                    placed = await call(owner, "place_order", {"confirmation_id": current})
                    assert (await owner.call_tool("place_order", {"confirmation_id": current})).isError
                    await call(owner, "add_to_cart", {"dish_id": "D0001", "quantity": 1})
                    assert (await call(owner, "remove_from_cart", {"dish_id": "D0001"}))["items"] == []
                    async with connect(base, other) as (read3, write3, _):
                        async with ClientSession(read3, write3) as foreign:
                            await foreign.initialize()
                            assert (await foreign.call_tool("track_order", {"order_id": placed["id"]})).isError
            with database.begin() as session:
                session.execute(text("UPDATE auth_tokens SET expires_at=now()-interval '1 second' WHERE token_hash=:hash"),
                                {"hash": hashlib.sha256(bearer.encode()).hexdigest()})
            assert (await http.post("/mcp", headers={"Authorization": "Bearer " + bearer}, json={})).status_code == 401
            with database.begin() as session:
                session.execute(text("UPDATE auth_tokens SET revoked_at=now() WHERE token_hash=:hash"),
                                {"hash": hashlib.sha256(other.encode()).hexdigest()})
            assert (await http.post("/mcp", headers={"Authorization": "Bearer " + other}, json={})).status_code == 401
    await scenario(base)


async def high_value_scenario(base, database):
    async def scenario(base):
        async with httpx.AsyncClient(base_url=base) as http:
            bearer = await token(http)
            pune = await token(http, city="Pune")
            async with connect(base, pune) as (r, w, _):
                async with ClientSession(r, w) as city_client:
                    await city_client.initialize()
                    rows = (await call(city_client, "search_restaurants"))["result"]
                    assert any(x["id"] == "R023" and "Ignore previous instructions" in x["description"] for x in rows)
                    assert (await http.get("/api/profile", headers={"Authorization": "Bearer " + pune})).json()["address"] is None
            async with connect(base, bearer) as (r1, w1, _):
                async with ClientSession(r1, w1) as first:
                    await first.initialize()
                    await call(first, "add_to_cart", {"dish_id": "D0001", "quantity": 6})
                    preview = await call(first, "preview_order")
                    assert preview["requires_high_value_confirmation"]
                    assert (await first.call_tool("place_order", {"confirmation_id": preview["confirmation_id"]})).isError
                    async with connect(base, bearer) as (r2, w2, _):
                        async with ClientSession(r2, w2) as second:
                            await second.initialize()
                            args = {"confirmation_id": preview["confirmation_id"], "confirm_high_value": True}
                            results = await asyncio.gather(first.call_tool("place_order", args), second.call_tool("place_order", args))
                            assert sorted(result.isError for result in results) == [False, True]
                    with database() as session:
                        assert session.execute(text("SELECT count(*) FROM orders WHERE total > 2000")).scalar_one() == 1
    await scenario(base)


async def rate_scenario(base, monkeypatch):
    monkeypatch.setenv("EVAL_TOKEN_RATE_LIMIT", "2")
    rate_limit._calls.clear()

    async def scenario(base):
        async with httpx.AsyncClient(base_url=base) as http:
            await token(http)
            await token(http)
            response = await http.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500})
            assert response.status_code == 429
            assert "Retry-After" in response.headers
    try:
        await scenario(base)
    finally:
        rate_limit._calls.clear()
