import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.main import app


def test_health():
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_source_identifiers():
    source = Path(__file__).resolve().parents[2] / "data" / "twiggy_genie_v1"
    restaurants = json.loads((source / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((source / "dishes.json").read_text(encoding="utf-8"))
    assert len(restaurants) == len({r["id"] for r in restaurants}) == 120
    assert len(dishes) == len({d["id"] for d in dishes}) == 3000
    assert restaurants[0]["id"] == "R001"
    assert dishes[0]["id"] == "D0001"
    assert {d["restaurant_id"] for d in dishes} <= {r["id"] for r in restaurants}
