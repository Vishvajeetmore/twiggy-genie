"""Check the target PostgreSQL database after a one-time official dataset import."""
import os

from sqlalchemy import text

from backend.app.db import engine


def main():
    if not os.getenv("DATABASE_URL"):
        raise SystemExit("Set DATABASE_URL for the target database before verification")
    with engine.connect() as connection:
        restaurants = connection.scalar(text("SELECT count(*) FROM restaurants"))
        dishes = connection.scalar(text("SELECT count(*) FROM dishes"))
        orphan_dishes = connection.scalar(text(
            "SELECT count(*) FROM dishes d LEFT JOIN restaurants r ON r.id=d.restaurant_id WHERE r.id IS NULL"
        ))
        restaurant_range = connection.execute(text("SELECT min(id), max(id) FROM restaurants")).one()
        dish_range = connection.execute(text("SELECT min(id), max(id) FROM dishes")).one()
    print(f"restaurants={restaurants}, dishes={dishes}, orphan_dishes={orphan_dishes}")
    print(f"restaurant_ids={restaurant_range[0]}..{restaurant_range[1]}, dish_ids={dish_range[0]}..{dish_range[1]}")
    if (restaurants, dishes, orphan_dishes, tuple(restaurant_range), tuple(dish_range)) != (
        120, 3000, 0, ("R001", "R120"), ("D0001", "D3000")
    ):
        raise SystemExit("Unexpected dataset counts or identifiers")


if __name__ == "__main__":
    main()
