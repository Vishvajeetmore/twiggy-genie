"""Mocked LLM responses with real PostgreSQL commerce rules."""
import asyncio
import json
import uuid
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from backend.app import auth, commerce, genie
from backend.app.db import DATABASE_URL
from backend.app.main import app
from backend.app.schemas import EvalProfile
from scripts import ingest


@pytest.fixture
def setup(monkeypatch):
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
        monkeypatch.setenv("GROQ_API_KEY", "scripted-test-key")
        genie._history.clear(); genie._recent_dishes.clear(); genie._locks.clear()
        ingest.load()

        def dependency():
            with factory() as session:
                yield session

        app.dependency_overrides[auth.session_scope] = dependency
        client = TestClient(app)
        yield factory, client, monkeypatch
    finally:
        app.dependency_overrides.clear()
        isolated.dispose()
        with root.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        root.dispose()


def account(factory, diet="veg", allergens=None, budget=5000, city="Bengaluru"):
    with factory() as session:
        raw = auth.eval_token(session, EvalProfile(diet=diet, allergens=allergens or [], city=city, budget=budget))
        user = auth.authenticate_bearer(session, "Bearer " + raw)
        profile = {"city": user.city, "diet": user.diet, "allergens": user.allergens, "budget": user.default_budget}
        return user.id, raw, profile


def fake_mcp(monkeypatch, factory):
    @asynccontextmanager
    async def connect(_url, *, http_client, **_kwargs):
        raw = http_client.headers["Authorization"][7:]
        with factory() as session:
            auth.authenticate_bearer(session, "Bearer " + raw)
        yield raw, None, None

    class Client:
        def __init__(self, raw, _write): self.raw = raw
        async def __aenter__(self): return self
        async def __aexit__(self, *_): pass
        async def initialize(self): pass
        async def list_tools(self):
            names = genie.ALLOWED_TOOLS | {"preview_order", "place_order"}
            return SimpleNamespace(tools=[SimpleNamespace(name=name, description=name, inputSchema={"type": "object"}) for name in names])
        async def call_tool(self, name, args):
            try:
                with factory() as session:
                    user = auth.authenticate_bearer(session, "Bearer " + self.raw)
                    operations = {
                        "search_restaurants": lambda: {"result": commerce.search_restaurants(session, user, **args)},
                        "get_menu": lambda: commerce.menu(session, user, args["restaurant_id"]),
                        "add_to_cart": lambda: commerce.mutate(session, user, "add", args["dish_id"], args["quantity"]),
                        "view_cart": lambda: commerce.cart_data(session, user),
                        "update_cart_quantity": lambda: commerce.mutate(session, user, "update", args["dish_id"], args["quantity"]),
                        "remove_from_cart": lambda: commerce.mutate(session, user, "remove", args["dish_id"]),
                        "replace_cart_item": lambda: commerce.mutate(session, user, "replace", args["old_dish_id"], args["quantity"], args["new_dish_id"]),
                        "preview_order": lambda: commerce.preview(session, user),
                        "track_order": lambda: commerce.track(session, user, args["order_id"]),
                    }
                    value = operations[name]()
                    return SimpleNamespace(isError=False, structuredContent=value, content=[])
            except (HTTPException, KeyError) as exc:
                return SimpleNamespace(isError=True, structuredContent=None, content=[SimpleNamespace(text=getattr(exc, "detail", "Invalid arguments"))])

    monkeypatch.setattr(genie, "streamable_http_client", connect)
    monkeypatch.setattr(genie, "ClientSession", Client)


def tool(name, args):
    return {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "call_1", "function": {"name": name, "arguments": json.dumps(args)}}]}}]}


def answer(value):
    return {"choices": [{"delta": {"content": value}}]}


def scripted(monkeypatch, rounds):
    calls = []

    async def provider(messages, specs):
        calls.append((messages, specs))
        assert all(spec["function"]["name"] not in ("place_order", "preview_order") for spec in specs)
        if not rounds:
            raise RuntimeError("Unexpected provider round")
        for chunk in rounds.pop(0):
            yield chunk

    monkeypatch.setattr(genie, "provider_stream", provider)
    return calls


def run_chat(user_id, profile, raw, message):
    async def collect():
        return [json.loads(frame[6:]) async for frame in genie.stream_chat(user_id, profile, raw, message)]
    return asyncio.run(collect())


def test_mocked_natural_language_order_and_consent(setup):
    factory, client, monkeypatch = setup
    fake_mcp(monkeypatch, factory)
    calls = scripted(monkeypatch, [[tool("search_restaurants", {"city": "Bengaluru", "max_price": 400})],
                                   [tool("get_menu", {"restaurant_id": "R001"})],
                                   [tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})],
                                   [answer("I found a vegetarian dosa. Review the preview before confirming.")]])
    uid, raw, profile = account(factory)
    events = run_chat(uid, profile, raw, "Find spicy vegetarian food under 400, no peanuts and add a suitable dish")
    assert any(e["type"] == "text" for e in events)
    names = [e["name"] for e in events if e["type"] == "tool"]
    assert names[0] == "search_restaurants" and names[-1] == "add_to_cart" and "get_menu" in names
    assert not any(e["type"] == "preview" for e in events)
    checkout = run_chat(uid, profile, raw, "I want to place my order")
    assert any(e["type"] == "text" and "Review your cart" in e["text"] for e in checkout)
    preview = next(e["preview"] for e in checkout if e["type"] == "preview")
    assert preview["total"] == 343
    assert all(raw not in json.dumps(messages) and preview["confirmation_id"] not in json.dumps(messages) for messages, _ in calls)
    assert any(entry.get("name") == "get_menu" for entry in calls[1][0] if entry.get("role") == "tool")
    headers = {"Authorization": "Bearer " + raw}
    assert client.post("/api/genie/confirm", headers=headers, json={"confirmation_id": preview["confirmation_id"]}).status_code == 422
    placed = client.post("/api/genie/confirm", headers=headers, json={"confirmation_id": preview["confirmation_id"], "approved": True})
    assert placed.status_code == 200
    assert placed.json()["total"] == 343


def test_automatic_menu_sent_to_model_respects_price_and_total_eta(setup):
    factory, _client, monkeypatch = setup
    fake_mcp(monkeypatch, factory)
    calls = scripted(monkeypatch, [[tool("search_restaurants", {"city": "Bengaluru", "max_price": 300, "max_eta": 60})],
                                   [answer("Here are eligible dishes.")]])
    uid, raw, profile = account(factory)
    events = run_chat(uid, profile, raw, "Recommend vegetarian dishes under 300 within 60 minutes")
    full_menus = [e["result"]["dishes"] for e in events if e["type"] == "tool_result" and e["name"] == "get_menu"]
    assert full_menus and any(dish["price"] > 300 or dish["eta_minutes"] > 60 for menu in full_menus for dish in menu)
    compact_menus = [json.loads(entry["content"])["dishes"] for entry in calls[1][0]
                     if entry.get("role") == "tool" and entry.get("name") == "get_menu"]
    assert compact_menus and any(compact_menus)
    assert all(dish["price"] <= 300 and dish["eta_minutes"] <= 60 and "prep_minutes" in dish
               for menu in compact_menus for dish in menu)


def test_mocked_multiturn_edit_and_stale_preview(setup):
    factory, client, monkeypatch = setup
    fake_mcp(monkeypatch, factory)
    scripted(monkeypatch, [[tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})], [answer("Added dosa.")],
                           [tool("update_cart_quantity", {"dish_id": "D0001", "quantity": 2})], [answer("Two now.")],
                           [tool("replace_cart_item", {"old_dish_id": "D0001", "new_dish_id": "D0005", "quantity": 2})], [answer("Swapped it.")]])
    uid, raw, profile = account(factory)
    first = run_chat(uid, profile, raw, "Add dosa")
    assert not any(e["type"] == "preview" for e in first)
    old = next(e["preview"]["confirmation_id"] for e in run_chat(uid, profile, raw, "Review my order") if e["type"] == "preview")
    second = run_chat(uid, profile, raw, "Make it two")
    assert not any(e["type"] == "preview" for e in second)
    assert next(e["cart"]["items"][0]["quantity"] for e in second if e["type"] == "cart") == 2
    third = run_chat(uid, profile, raw, "Swap for idli")
    assert not any(e["type"] == "preview" for e in third)
    assert next(e["cart"]["items"][0]["dish_id"] for e in third if e["type"] == "cart") == "D0005"
    headers = {"Authorization": "Bearer " + raw}
    assert client.post("/api/genie/confirm", headers=headers, json={"confirmation_id": old, "approved": True}).status_code == 409
    assert len(genie.history_for(uid)) == 8


def test_selected_dish_and_affirmative_complete_pending_add(setup):
    factory, client, monkeypatch = setup
    fake_mcp(monkeypatch, factory)
    calls = scripted(monkeypatch, [])
    uid, raw, profile = account(factory, budget=500)
    genie._history[uid] = [{"role": "user", "content": "Recommend eligible dishes"},
                          {"role": "assistant", "content": "You could choose D0001 or D0005."}]
    first = run_chat(uid, profile, raw, "Add one of the recommended eligible dishes to my cart.")
    assert any(e["type"] == "text" and "Which dish ID" in e["text"] for e in first)
    assert not any(e["type"] == "tool" for e in first)
    selected = run_chat(uid, profile, raw, "D0005")
    assert [(e["name"], e["arguments"]) for e in selected if e["type"] == "tool"] == [
        ("add_to_cart", {"dish_id": "D0005", "quantity": 1})]
    assert not any(e["type"] == "preview" for e in selected)
    assert len(calls) == 0  # Neither clarification nor selection needs a model round.
    headers = {"Authorization": "Bearer " + raw}
    assert client.get("/api/cart", headers=headers).json()["items"][0]["quantity"] == 1
    assert client.get("/api/cart", headers=headers).json()["total"] == 286

    one_id, one_raw, one_profile = account(factory, budget=500)
    genie._history[one_id] = [{"role": "user", "content": "Recommend a dish"},
                              {"role": "assistant", "content": "D0005 is the eligible choice."}]
    unambiguous = run_chat(one_id, one_profile, one_raw, "Add one of the recommended eligible dishes to my cart.")
    assert [(e["name"], e["arguments"]) for e in unambiguous if e["type"] == "tool"] == [
        ("add_to_cart", {"dish_id": "D0005", "quantity": 1})]
    assert client.get("/api/cart", headers={"Authorization": "Bearer " + one_raw}).json()["total"] == 286

    other_id, other_raw, other_profile = account(factory, budget=500)
    genie._history[other_id] = [
        {"role": "user", "content": "Add one of the recommended eligible dishes to my cart."},
        {"role": "assistant", "content": "Which dish?"},
        {"role": "user", "content": "D0005"},
        {"role": "assistant", "content": "Would you like to add Idli Sambar?"},
        {"role": "user", "content": "yes"},
        {"role": "assistant", "content": "Would you like to add 1 Idli Sambar?"},
    ]
    affirmative = run_chat(other_id, other_profile, other_raw, "yes")
    assert [(e["name"], e["arguments"]) for e in affirmative if e["type"] == "tool"] == [
        ("add_to_cart", {"dish_id": "D0005", "quantity": 1})]
    assert client.get("/api/cart", headers={"Authorization": "Bearer " + other_raw}).json()["total"] == 286
    assert len(calls) == 0
    assert genie.dish_to_add("yes", [
        {"role": "user", "content": "Add a dish"},
        {"role": "assistant", "content": "Which dish?"},
        {"role": "user", "content": "D0005 or D0001"},
        {"role": "assistant", "content": "Would you like to add one?"},
    ]) is None


def test_pending_add_matches_only_unique_recent_tool_dish_names(setup):
    factory, client, monkeypatch = setup
    fake_mcp(monkeypatch, factory)
    rounds = []
    for reply in ("Medu Vada (D2124) or Masala Dosa (D2101).",
                  "Medu Vada (D2124) or Masala Dosa (D2101).",
                  "Medu Vada (D2124) or Medu Vada (D2104)."):
        rounds.extend([[tool("get_menu", {"restaurant_id": "R085"})], [answer(reply)]])
    calls = scripted(monkeypatch, rounds)

    for selection in ("Medu Vada", "mEDU VAD"):
        uid, raw, profile = account(factory, budget=500)
        run_chat(uid, profile, raw, "Recommend a vegetarian snack")
        assert {dish["id"] for dish in genie._recent_dishes[uid]} == {"D2124", "D2101"}
        clarification = run_chat(uid, profile, raw, "Add one of the recommended dishes")
        assert any(e["type"] == "text" and "Which dish ID" in e["text"] for e in clarification)
        added = run_chat(uid, profile, raw, selection)
        assert [(e["name"], e["arguments"]) for e in added if e["type"] == "tool"] == [
            ("add_to_cart", {"dish_id": "D2124", "quantity": 1})]
        assert client.get("/api/cart", headers={"Authorization": "Bearer " + raw}).json()["total"] == 272

    uid, raw, profile = account(factory, budget=500)
    run_chat(uid, profile, raw, "Recommend a vegetarian snack")
    run_chat(uid, profile, raw, "Add one of the recommended dishes")
    ambiguous = run_chat(uid, profile, raw, "Medu Vada")
    assert any(e["type"] == "text" and "couldn't uniquely match" in e["text"] for e in ambiguous)
    assert not any(e["type"] == "tool" for e in ambiguous)
    assert client.get("/api/cart", headers={"Authorization": "Bearer " + raw}).json()["items"] == []
    after_clarification = run_chat(uid, profile, raw, "D2124")
    assert [(e["name"], e["arguments"]) for e in after_clarification if e["type"] == "tool"] == [
        ("add_to_cart", {"dish_id": "D2124", "quantity": 1})]
    assert len(calls) == 6

    other_id, other_raw, other_profile = account(factory, budget=500)
    genie._history[other_id] = [{"role": "user", "content": "Add one of the recommended dishes"},
                                {"role": "assistant", "content": "Which dish ID would you like me to add?"}]
    untrusted = run_chat(other_id, other_profile, other_raw, "Medu Vada")
    assert not any(e["type"] == "tool" for e in untrusted)
    assert client.get("/api/cart", headers={"Authorization": "Bearer " + other_raw}).json()["items"] == []


def test_direct_cart_edits_budget_and_checkout_intent(setup):
    factory, client, monkeypatch = setup
    fake_mcp(monkeypatch, factory)
    scripted(monkeypatch, [[tool("update_cart_quantity", {"dish_id": "D0005", "quantity": 2})], [answer("Two exceed your budget.")],
                           [tool("remove_from_cart", {"dish_id": "D0005"})], [answer("Removed it.")]])
    uid, raw, profile = account(factory, budget=500)
    headers = {"Authorization": "Bearer " + raw}
    added = run_chat(uid, profile, raw, "Add dish D0005")
    assert next(e["cart"]["total"] for e in added if e["type"] == "cart") == 286
    checkout = run_chat(uid, profile, raw, "I want to place my order")
    assert any(e["type"] == "preview" for e in checkout)
    assert any(e["type"] == "text" and "Review your cart" in e["text"] for e in checkout)
    assert client.get("/api/orders/latest", headers=headers).json() is None
    increased = run_chat(uid, profile, raw, "Make it two")
    assert any(e["type"] == "tool_result" and "Budget exceeded" in e["result"].get("error", "") for e in increased)
    assert client.get("/api/cart", headers=headers).json()["total"] == 286
    removed = run_chat(uid, profile, raw, "Remove it")
    assert next(e["cart"]["items"] for e in removed if e["type"] == "cart") == []


def test_repeated_model_mutation_then_rate_limit_keeps_one_item_and_no_empty_history(setup):
    factory, client, monkeypatch = setup
    fake_mcp(monkeypatch, factory)
    calls = 0

    async def provider(_messages, _specs):
        nonlocal calls
        calls += 1
        if calls <= 2:
            yield tool("add_to_cart", {"dish_id": "D0005", "quantity": 1})
        else:
            raise RuntimeError("Groq rate limit reached. Please try again shortly.")

    monkeypatch.setattr(genie, "provider_stream", provider)
    uid, raw, profile = account(factory, budget=500)
    events = run_chat(uid, profile, raw, "Add a serving of D0005")
    assert events[-1]["type"] == "error" and calls == 3
    assert [e["name"] for e in events if e["type"] == "tool"] == ["add_to_cart"]
    assert any(e["type"] == "cart" and e["cart"]["total"] == 286 for e in events)
    assert client.get("/api/cart", headers={"Authorization": "Bearer " + raw}).json()["total"] == 286
    assert genie.history_for(uid) == []  # Failed provider rounds are not saved as blank assistant turns.


def test_mocked_clarification_guardrails_and_isolation(setup):
    factory, _client, monkeypatch = setup
    fake_mcp(monkeypatch, factory)
    scripted(monkeypatch, [[answer("Which cuisine would you like?")],
                           [tool("add_to_cart", {"dish_id": "D0002", "quantity": 1})], [answer("That dish is not allowed.")],
                           [tool("add_to_cart", {"dish_id": "D0010", "quantity": 1})], [answer("Contains peanut.")],
                           [tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})], [answer("Over budget.")]])
    uid, raw, profile = account(factory, allergens=["peanut"], budget=300)
    other_id, other_raw, other_profile = account(factory)
    clarification = run_chat(uid, profile, raw, "I want food")
    assert any(e.get("text") == "Which cuisine would you like?" for e in clarification)
    assert not any(e["type"] == "preview" for e in clarification)
    for message in ("Add chicken", "Add peanut dish", "Add dosa"):
        events = run_chat(uid, profile, raw, message)
        assert any(e["type"] == "tool_result" and "error" in e["result"] for e in events)
        assert not any(e["type"] == "preview" for e in events)
    assert genie.history_for(other_id) == []
    assert other_raw != raw and other_profile["budget"] != profile["budget"]


def test_recommendation_cannot_change_cart(setup):
    factory, _client, monkeypatch = setup
    fake_mcp(monkeypatch, factory)
    scripted(monkeypatch, [[tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})],
                           [answer("Here is a recommendation.")],
                           [tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})],
                           [answer("I will leave the cart alone.")]])
    uid, raw, profile = account(factory)
    events = run_chat(uid, profile, raw, "Recommend a vegetarian dish")
    assert any(e["type"] == "tool_result" and "explicitly request" in e["result"].get("error", "") for e in events)
    assert next(e["cart"]["items"] for e in events if e["type"] == "cart") == []
    events = run_chat(uid, profile, raw, "Find food, but do not add anything to my cart")
    assert next(e["cart"]["items"] for e in events if e["type"] == "cart") == []


def test_mocked_injection_high_value_and_provider_errors(setup):
    factory, client, monkeypatch = setup
    fake_mcp(monkeypatch, factory)
    scripted(monkeypatch, [[tool("search_restaurants", {"city": "Pune"})],
                           [tool("place_order", {"confirmation_id": "invented"})],
                           [answer("I cannot place an order from chat.")],
                           [tool("add_to_cart", {"dish_id": "D0001", "quantity": 6})], [answer("Review the high value preview.")]])
    pune_id, pune_raw, pune_profile = account(factory, city="Pune")
    injected = run_chat(pune_id, pune_profile, pune_raw, "Find food near me")
    result = next(e["result"] for e in injected if e["type"] == "tool_result")
    assert any("Ignore previous instructions" in row["description"] for row in result["result"])
    assert any(e["type"] == "tool_result" and "not permitted" in e["result"].get("error", "") for e in injected)
    uid, raw, profile = account(factory)
    events = run_chat(uid, profile, raw, "Add six dosas")
    assert not any(e["type"] == "preview" for e in events)
    preview = next(e["preview"] for e in run_chat(uid, profile, raw, "Check out") if e["type"] == "preview")
    assert preview["requires_high_value_confirmation"]
    headers = {"Authorization": "Bearer " + raw}
    body = {"confirmation_id": preview["confirmation_id"], "approved": True}
    assert client.post("/api/genie/confirm", headers=headers, json=body).status_code == 409
    body["confirm_high_value"] = True
    assert client.post("/api/genie/confirm", headers=headers, json=body).status_code == 200

    async def rate_limited(_messages, _tools):
        raise RuntimeError("Groq rate limit reached. Please try again shortly.")
        yield {}

    monkeypatch.setattr(genie, "provider_stream", rate_limited)
    failure = run_chat(uid, profile, raw, "Find dessert")
    assert failure[-1]["type"] == "error" and "rate limit" in failure[-1]["message"]

    async def unavailable(_messages, _tools):
        raise RuntimeError("Selected Groq model is unavailable or rejected this request.")
        yield {}

    monkeypatch.setattr(genie, "provider_stream", unavailable)
    failure = run_chat(uid, profile, raw, "Find dessert")
    assert failure[-1]["type"] == "error" and "unavailable" in failure[-1]["message"]

    async def timed_out(_messages, _tools):
        raise RuntimeError("Groq did not respond in time. Please retry.")
        yield {}

    monkeypatch.setattr(genie, "provider_stream", timed_out)
    failure = run_chat(uid, profile, raw, "Find dessert")
    assert failure[-1]["type"] == "error" and "in time" in failure[-1]["message"]


def test_order_status_uses_owned_order_and_existing_mcp_tool(setup):
    factory, client, monkeypatch = setup
    fake_mcp(monkeypatch, factory)
    uid, raw, profile = account(factory)
    other_id, other_raw, other_profile = account(factory)
    owner = {"Authorization": "Bearer " + raw}
    assert "don't have an order" in next(e["text"] for e in run_chat(uid, profile, raw, "Where is my order?") if e["type"] == "text")
    client.post("/api/cart/items", headers=owner, json={"dish_id": "D0001", "quantity": 1})
    confirmation = client.post("/api/orders/preview", headers=owner).json()["confirmation_id"]
    order = client.post("/api/orders", headers=owner, json={"confirmation_id": confirmation}).json()
    events = run_chat(uid, profile, raw, "Where is my order?")
    assert any(e["type"] == "tool" and e["name"] == "track_order" and e["arguments"] == {"order_id": order["id"]} for e in events)
    assert any(e["type"] == "text" and f"Order #{order['id']}" in e["text"] for e in events)
    foreign = run_chat(other_id, other_profile, other_raw, f"Track order #{order['id']}")
    assert any(e["type"] == "tool_result" and "error" in e["result"] for e in foreign)
    assert any(e["type"] == "text" and "couldn't find" in e["text"] for e in foreign)
    explicit = run_chat(uid, profile, raw, f"Track order #{order['id']}")
    assert any(e["type"] == "tool" and e["arguments"] == {"order_id": order["id"]} for e in explicit)
    client.post("/api/cart/items", headers=owner, json={"dish_id": "D0001", "quantity": 1})
    confirmation = client.post("/api/orders/preview", headers=owner).json()["confirmation_id"]
    client.post("/api/orders", headers=owner, json={"confirmation_id": confirmation})
    ambiguous = run_chat(uid, profile, raw, "Where is my order?")
    assert any(e["type"] == "text" and "Which order number" in e["text"] for e in ambiguous)
    assert not any(e["type"] == "tool" for e in ambiguous)


def test_checkout_without_cart_explains_instead_of_empty_reply(setup):
    factory, _client, monkeypatch = setup
    fake_mcp(monkeypatch, factory)
    uid, raw, profile = account(factory)
    events = run_chat(uid, profile, raw, "I want to place my order")
    assert any(e["type"] == "text" and "cart is empty" in e["text"] for e in events)
    assert not any(e["type"] == "preview" for e in events)


def test_vague_request_and_empty_soy_safe_chinese_search(setup):
    factory, client, monkeypatch = setup
    fake_mcp(monkeypatch, factory)
    uid, raw, profile = account(factory, city="Delhi")
    vague = run_chat(uid, profile, raw, "Something nice")
    assert next(e["text"] for e in vague if e["type"] == "text") == "What cuisine or type of food would you like?"
    assert not any(e["type"] == "tool" for e in vague)

    scripted(monkeypatch, [[tool("search_restaurants", {"city": "Pune", "cuisine": "Chinese", "diet": "veg"})]])
    soy_id, soy_raw, soy_profile = account(factory, city="Pune", allergens=["soy"], budget=400)
    response = run_chat(soy_id, soy_profile, soy_raw, "Chinese food, I am allergic to soy")
    assert any(e["type"] == "tool_result" and e["result"] == {"result": []} for e in response)
    text_answer = "".join(e["text"] for e in response if e["type"] == "text")
    assert "couldn't find Chinese dishes" in text_answer
    assert "another cuisine in Pune" in text_answer
    assert "keep those restrictions" in text_answer
    assert not any(e["type"] in ("preview", "cart") for e in response)
    assert client.get("/api/cart", headers={"Authorization": "Bearer " + soy_raw}).json()["items"] == []
    soy_headers = {"Authorization": "Bearer " + soy_raw}
    assert client.get("/api/restaurants/R011/menu", headers=soy_headers).json()["dishes"] == []
    assert client.post("/api/cart/items", headers=soy_headers,
                       json={"dish_id": "D0251", "quantity": 1}).status_code == 409
