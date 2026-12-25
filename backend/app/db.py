import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, sessionmaker


load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)
def psycopg_url(value: str) -> str:
    """Accept Neon's standard PostgreSQL URL with the installed psycopg driver."""
    return value.replace("postgresql://", "postgresql+psycopg://", 1) if value.startswith("postgresql://") else value


DATABASE_URL = psycopg_url(os.getenv("DATABASE_URL", "postgresql+psycopg://twiggy:twiggy_local@127.0.0.1:54329/twiggy_genie"))
engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_recycle=240,
                       pool_size=3, max_overflow=2, pool_timeout=10,
                       connect_args={"connect_timeout": 15})
SessionLocal = sessionmaker(bind=engine)


def transient_disconnect(exc: OperationalError) -> bool:
    """Recognize a dropped PostgreSQL connection without retrying arbitrary SQL errors."""
    state = getattr(exc.orig, "sqlstate", None)
    return bool(exc.connection_invalidated or (state and (state.startswith("08") or state in {"57P01", "57P02", "57P03"})))


class Base(DeclarativeBase):
    pass
