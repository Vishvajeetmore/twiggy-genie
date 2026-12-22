"""Real PostgreSQL migration and ingestion test in a disposable schema."""
import json
import uuid
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from backend.app.db import DATABASE_URL
from scripts import ingest


def test_migration_and_repeated_ingestion(monkeypatch):
    schema = "test_" + uuid.uuid4().hex
    engine = create_engine(DATABASE_URL, connect_args={"connect_timeout": 3})
    root = Path(__file__).resolve().parents[2]
    source = root / "data" / "twiggy_genie_v1"
    restaurants = json.loads((source / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((source / "dishes.json").read_text(encoding="utf-8"))
    with engine.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    try:
        with engine.connect() as connection:
            connection.execute(text(f'SET search_path TO "{schema}"'))
            config = Config(str(root / "backend" / "alembic.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
            connection.commit()
            monkeypatch.setattr(ingest, "SessionLocal", sessionmaker(bind=connection))
            ingest.load()
            ingest.load()
            assert connection.scalar(text("SELECT count(*) FROM restaurants")) == 120
            assert connection.scalar(text("SELECT count(*) FROM dishes")) == 3000
            assert set(connection.scalars(text("SELECT id FROM restaurants"))) == {r["id"] for r in restaurants}
            assert set(connection.scalars(text("SELECT id FROM dishes"))) == {d["id"] for d in dishes}
            assert connection.scalar(text("SELECT count(*) FROM dishes d LEFT JOIN restaurants r ON r.id=d.restaurant_id WHERE r.id IS NULL")) == 0
            assert connection.scalar(text("SELECT count(*)-count(DISTINCT id) FROM restaurants")) == 0
            assert connection.scalar(text("SELECT count(*)-count(DISTINCT id) FROM dishes")) == 0
    finally:
        with engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        engine.dispose()
