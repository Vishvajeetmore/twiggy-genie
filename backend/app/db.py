import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg://twiggy:twiggy_local@127.0.0.1:54329/twiggy_genie")
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    pass
