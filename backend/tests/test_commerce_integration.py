import concurrent.futures
import uuid
from datetime import datetime
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from backend.app import auth, commerce
from backend.app.db import DATABASE_URL
from backend.app.main import app
from scripts import ingest

actual_is_open = commerce.is_open


@pytest.fixture(scope="module")
def api():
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
        old_ingest = ingest.SessionLocal
        ingest.SessionLocal = factory
        ingest.load()

        def dependency():
            with factory() as session:
                yield session

        app.dependency_overrides[auth.session_scope] = dependency
        old_open = commerce.is_open
        commerce.is_open = lambda restaurant, at=None: bool(restaurant.is_open)
        client = TestClient(app)
        try:
            yield client, factory
        finally:
            client.close()
    finally:
        app.dependency_overrides.clear()
        ingest.SessionLocal = old_ingest
        commerce.is_open = old_open
        isolated.dispose()
        with root.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        root.dispose()


def eval_user(client, diet="veg", allergens=None, budget=5000):
    response = client.post("/api/eval/token", json={"diet": diet, "allergens": allergens or [], "city": "Bengaluru", "budget": budget})
    assert response.status_code == 200, response.text
    assert set(response.json()) == {"token"}
    return {"Authorization": "Bearer " + response.json()["token"]}


def test_auth_and_eval_contract(api):
    client, factory = api
    body = {"email": "Owner@Example.com", "password": "long-password-123", "city": "Bengaluru", "diet": "veg", "allergens": ["peanuts"], "budget": 500}
    signed = client.post("/api/auth/signup", json=body)
    assert signed.status_code == 200
    token = signed.json()["token"]
    assert client.post("/api/auth/login", json={"email": body["email"], "password": "wrong-password"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": body["email"], "password": body["password"]}).status_code == 200
    assert client.get("/api/profile", headers={"Authorization": "Bearer " + token}).json()["email"] == "owner@example.com"
    assert client.get("/api/profile", headers={"Authorization": "Bearer invalid"}).status_code == 401
    with factory() as session:
        row = session.execute(text("SELECT password_hash FROM users WHERE email='owner@example.com'")).scalar_one()
        assert row.startswith("$argon2id$")
        assert session.execute(text("SELECT count(*) FROM auth_tokens WHERE token_hash=:token"), {"token": token}).scalar_one() == 0
    first, second = eval_user(client), eval_user(client)
    assert client.get("/api/profile", headers=first).json()["id"] != client.get("/api/profile", headers=second).json()["id"]
    with factory.begin() as session:
        session.execute(text("UPDATE auth_tokens SET expires_at=now()-interval '1 second' WHERE token_hash=:hash"),
                        {"hash": __import__("hashlib").sha256(first["Authorization"][7:].encode()).hexdigest()})
    assert client.get("/api/profile", headers=first).status_code == 401
    assert client.post("/api/auth/logout", headers={"Authorization": "Bearer " + token}).status_code == 200
    assert client.get("/api/profile", headers={"Authorization": "Bearer " + token}).status_code == 401
    assert client.post("/api/eval/token", json={"diet": "invalid", "allergens": [], "city": "Bengaluru", "budget": 500}).status_code == 422


def test_search_menu_and_guardrails(api):
    client, factory = api
    headers = eval_user(client, allergens=["peanuts"], budget=500)
    matches = client.get("/api/restaurants", headers=headers, params={"city": "Bengaluru", "cuisine": "South Indian", "max_price": 300})
    assert matches.status_code == 200
    assert matches.json() and all(r["city"] == "Bengaluru" and r["cuisine"] == "South Indian" and r["min_price"] <= 300 for r in matches.json())
    broader = client.get("/api/restaurants", headers=headers, params={"cuisine": "Indian", "max_price": 300}).json()
    assert broader and all("Indian" in row["cuisine"] for row in broader)
    assert client.get("/api/restaurants", headers=headers, params={"max_eta": 1}).json() == []
    assert client.get("/api/restaurants", headers=headers, params={"min_rating": 5}).json() == []
    menu = client.get("/api/restaurants/R001/menu", headers=headers)
    assert menu.status_code == 200
    assert all(d["veg_type"] == "veg" and "peanut" not in d["allergens"] for d in menu.json()["dishes"])
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0002", "quantity": 1}).status_code == 409
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0010", "quantity": 1}).status_code == 409
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 0}).status_code == 422
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 2}).status_code == 409
    with factory.begin() as session:
        session.execute(text("UPDATE restaurants SET is_open=false WHERE id='R001'"))
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1}).status_code == 409
    with factory.begin() as session:
        session.execute(text("UPDATE restaurants SET is_open=true WHERE id='R001'"))
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1}).status_code == 200


def test_late_night_browsing_preserves_order_availability(api, monkeypatch):
    client, _factory = api
    monkeypatch.setattr(commerce, "is_open", actual_is_open)
    headers = eval_user(client, budget=300)
    monkeypatch.setattr(commerce, "now", lambda: datetime(2026, 12, 22, 23, 34, tzinfo=commerce.IST))
    rows = client.get("/api/restaurants", headers=headers,
                      params={"city": "Bengaluru", "diet": "veg", "max_price": 300}).json()
    assert len(rows) == 18
    assert all(not row["is_open"] and row["open_hours"] == "10:00-23:00" and row["min_price"] <= 300 for row in rows)
    assert {"R013", "R091"}.isdisjoint(row["id"] for row in rows)
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0004", "quantity": 1}).status_code == 409

    monkeypatch.setattr(commerce, "now", lambda: datetime(2026, 12, 23, 12, 0, tzinfo=commerce.IST))
    daytime = client.get("/api/restaurants", headers=headers,
                         params={"city": "Bengaluru", "diet": "veg", "max_price": 300}).json()
    assert len(daytime) == 18 and all(row["is_open"] for row in daytime)
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0004", "quantity": 1}).status_code == 200


def test_overnight_schedule_uses_ist():
    restaurant = SimpleNamespace(is_open=True, open_hours="18:00-02:00")
    for hour, expected in [(17, False), (18, True), (23, True), (1, True), (2, False)]:
        at = datetime(2026, 12, 23, hour, 0, tzinfo=commerce.IST)
        assert actual_is_open(restaurant, at) is expected


def test_cart_confirmation_order_and_isolation(api):
    client, factory = api
    owner = eval_user(client)
    other = eval_user(client)
    cart = client.post("/api/cart/items", headers=owner, json={"dish_id": "D0001", "quantity": 1}).json()
    assert cart["total"] == 343
    assert client.patch("/api/cart/items/D0001", headers=owner, json={"quantity": 2}).json()["version"] == cart["version"] + 1
    assert client.put("/api/cart/items/D0001", headers=owner, json={"dish_id": "D0005", "quantity": 1}).status_code == 200
    stale = client.post("/api/orders/preview", headers=owner).json()["confirmation_id"]
    assert client.patch("/api/cart/items/D0005", headers=owner, json={"quantity": 2}).status_code == 200
    assert client.post("/api/orders", headers=owner, json={"confirmation_id": stale}).status_code == 409
    assert client.get("/api/cart", headers=other).json()["items"] == []
    current = client.post("/api/orders/preview", headers=owner).json()["confirmation_id"]
    assert client.post("/api/orders", headers=other, json={"confirmation_id": current}).status_code == 409
    with factory.begin() as session:
        session.execute(text("UPDATE order_confirmations SET expires_at=now()-interval '1 second' WHERE id_hash=:hash"),
                        {"hash": __import__("hashlib").sha256(current.encode()).hexdigest()})
    assert client.post("/api/orders", headers=owner, json={"confirmation_id": current}).status_code == 409
    valid = client.post("/api/orders/preview", headers=owner).json()["confirmation_id"]
    order = client.post("/api/orders", headers=owner, json={"confirmation_id": valid})
    assert order.status_code == 200, order.text
    order_id = order.json()["id"]
    assert client.post("/api/orders", headers=owner, json={"confirmation_id": valid}).status_code == 409
    assert client.get(f"/api/orders/{order_id}", headers=other).status_code == 404
    assert client.get(f"/api/orders/{order_id}", headers=owner).status_code == 200
    assert client.post(f"/api/orders/{order_id}/cancel", headers=owner).json()["status"] == "CANCELLED"


def test_high_value_and_concurrent_placement(api):
    client, factory = api
    headers = eval_user(client)
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 6}).status_code == 200
    preview = client.post("/api/orders/preview", headers=headers).json()
    assert preview["requires_high_value_confirmation"] is True
    body = {"confirmation_id": preview["confirmation_id"]}
    assert client.post("/api/orders", headers=headers, json=body).status_code == 409
    body["confirm_high_value"] = True
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: client.post("/api/orders", headers=headers, json=body).status_code, range(2)))
    assert sorted(results) == [200, 409]
    with factory() as session:
        assert session.execute(text("SELECT count(*) FROM orders WHERE total > 2000")).scalar_one() == 1


def test_database_constraints_cart_concurrency_and_untrusted_text(api):
    client, factory = api
    headers = eval_user(client, budget=5000)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1}).status_code, range(2)))
    assert results == [200, 200]
    assert client.get("/api/cart", headers=headers).json()["items"][0]["quantity"] == 2
    with factory.begin() as session:
        with pytest.raises(Exception):
            with session.begin_nested():
                session.execute(text("UPDATE cart_items SET quantity=0 WHERE dish_id='D0001'"))
        with pytest.raises(Exception):
            with session.begin_nested():
                session.execute(text("UPDATE users SET diet='unsafe' WHERE email LIKE 'eval-%'"))
    pune = client.post("/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Pune", "budget": 500}).json()
    rows = client.get("/api/restaurants", headers={"Authorization": "Bearer " + pune["token"]}).json()
    injected = [row for row in rows if row["id"] == "R023"]
    assert injected and "Ignore previous instructions" in injected[0]["description"]
    assert client.get("/api/profile", headers={"Authorization": "Bearer " + pune["token"]}).json()["address"] is None


def test_lifecycle_and_late_cancellation(api):
    client, factory = api
    headers = eval_user(client)
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    confirmation = client.post("/api/orders/preview", headers=headers).json()["confirmation_id"]
    order_id = client.post("/api/orders", headers=headers, json={"confirmation_id": confirmation}).json()["id"]
    with factory.begin() as session:
        session.execute(text("UPDATE orders SET created_at=now()-interval '5 minutes' WHERE id=:id"), {"id": order_id})
    assert client.get(f"/api/orders/{order_id}", headers=headers).json()["status"] == "DELIVERED"
    assert client.post(f"/api/orders/{order_id}/cancel", headers=headers).status_code == 409


def test_latest_order_is_owned_and_restores_terminal_states(api):
    client, factory = api
    owner, other = eval_user(client), eval_user(client)
    assert client.get("/api/orders/latest", headers=owner).json() is None
    assert client.get("/api/orders/latest", headers=other).json() is None
    assert client.post("/api/cart/items", headers=owner, json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    preview = client.post("/api/orders/preview", headers=owner).json()
    first = client.post("/api/orders", headers=owner, json={"confirmation_id": preview["confirmation_id"]}).json()
    assert client.get("/api/orders/latest", headers=owner).json()["id"] == first["id"]
    assert client.get("/api/orders/latest", headers=other).json() is None
    assert client.get(f"/api/orders/{first['id']}", headers=other).status_code == 404
    assert client.post(f"/api/orders/{first['id']}/cancel", headers=owner).json()["status"] == "CANCELLED"
    assert client.get("/api/orders/latest", headers=owner).json()["status"] == "CANCELLED"
    assert client.post("/api/cart/items", headers=owner, json={"dish_id": "D0005", "quantity": 1}).status_code == 200
    preview = client.post("/api/orders/preview", headers=owner).json()
    second = client.post("/api/orders", headers=owner, json={"confirmation_id": preview["confirmation_id"]}).json()
    assert client.get("/api/orders/latest", headers=owner).json()["id"] == second["id"]
    with factory.begin() as session:
        session.execute(text("UPDATE orders SET created_at=now()-interval '5 minutes' WHERE id=:id"), {"id": second["id"]})
    assert client.get("/api/orders/latest", headers=owner).json()["status"] == "DELIVERED"
    assert client.get("/api/orders/latest", headers=other).json() is None


def test_profile_change_invalidates_preview(api):
    client, _ = api
    headers = eval_user(client)
    assert client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 1}).status_code == 200
    confirmation = client.post("/api/orders/preview", headers=headers).json()["confirmation_id"]
    changed = client.put("/api/profile", headers=headers, json={"city": "Bengaluru", "address": "Test address", "diet": "veg", "allergens": [], "budget": 5000})
    assert changed.status_code == 200
    assert changed.json()["address"] == "Test address"
    assert client.post("/api/orders", headers=headers, json={"confirmation_id": confirmation}).status_code == 409
