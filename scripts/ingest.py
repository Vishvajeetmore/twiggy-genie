"""Idempotently load the official JSON dataset without changing its values."""
import json
from pathlib import Path

from sqlalchemy import select

from backend.app.db import SessionLocal
from backend.app.models import Dish, Restaurant


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "twiggy_genie_v1"


def load():
    restaurants = json.loads((DATA / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((DATA / "dishes.json").read_text(encoding="utf-8"))
    if len(restaurants) != 120 or len(dishes) != 3000:
        raise ValueError("Unexpected dataset counts")
    if len({r["id"] for r in restaurants}) != len(restaurants) or len({d["id"] for d in dishes}) != len(dishes):
        raise ValueError("Duplicate dataset IDs")
    if not {d["restaurant_id"] for d in dishes} <= {r["id"] for r in restaurants}:
        raise ValueError("Unknown restaurant reference")
    with SessionLocal.begin() as session:
        existing_r = set(session.scalars(select(Restaurant.id)))
        existing_d = set(session.scalars(select(Dish.id)))
        session.add_all(Restaurant(**r) for r in restaurants if r["id"] not in existing_r)
        session.flush()
        session.add_all(Dish(**d) for d in dishes if d["id"] not in existing_d)
    print(f"Loaded {len(restaurants)} restaurants and {len(dishes)} dishes; existing IDs skipped")


if __name__ == "__main__":
    load()
