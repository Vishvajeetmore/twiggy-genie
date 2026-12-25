"""Connection recovery tests against a disposable local PostgreSQL connection."""
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from backend.app import auth
from backend.app.db import DATABASE_URL, transient_disconnect


def failure(state="57P01"):
    return OperationalError("SELECT city", {}, SimpleNamespace(sqlstate=state))


def test_eval_city_read_retries_only_a_disconnection():
    class Session:
        attempts = 0
        invalidations = 0

        def scalar(self, _query):
            self.attempts += 1
            if self.attempts == 1:
                raise failure()
            return "Bengaluru"

        def invalidate(self):
            self.invalidations += 1

    session = Session()
    assert auth.check_city(session, "Bengaluru", retry_disconnect=True) == "Bengaluru"
    assert (session.attempts, session.invalidations) == (2, 1)


def test_eval_city_read_stops_after_one_retry():
    class Session:
        attempts = 0
        invalidations = 0

        def scalar(self, _query):
            self.attempts += 1
            raise failure()

        def invalidate(self):
            self.invalidations += 1

    session = Session()
    with pytest.raises(HTTPException) as caught:
        auth.check_city(session, "Bengaluru", retry_disconnect=True)
    assert caught.value.status_code == 503
    assert (session.attempts, session.invalidations) == (2, 2)
    assert not transient_disconnect(failure("23505"))


def test_pre_ping_reconnects_after_backend_termination():
    engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_size=1, max_overflow=0,
                           connect_args={"connect_timeout": 3})
    killer = create_engine(DATABASE_URL, connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as connection:
            pid = connection.scalar(text("SELECT pg_backend_pid()"))
        with killer.begin() as connection:
            assert connection.scalar(text("SELECT pg_terminate_backend(:pid)"), {"pid": pid})
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT 1")) == 1
            assert connection.scalar(text("SELECT pg_backend_pid()")) != pid
    finally:
        engine.dispose()
        killer.dispose()


def test_eval_read_recovers_from_live_connection_termination():
    engine = create_engine(DATABASE_URL, connect_args={"connect_timeout": 3})
    killer = create_engine(DATABASE_URL, connect_args={"connect_timeout": 3})
    try:
        with Session(engine) as session:
            pid = session.scalar(text("SELECT pg_backend_pid()"))
            with killer.begin() as connection:
                assert connection.scalar(text("SELECT pg_terminate_backend(:pid)"), {"pid": pid})
            assert auth.check_city(session, "Bengaluru", retry_disconnect=True) == "Bengaluru"
    finally:
        engine.dispose()
        killer.dispose()
