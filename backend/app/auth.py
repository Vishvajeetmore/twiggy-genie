import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError
from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from .db import SessionLocal, transient_disconnect
from .models import AuthToken, Restaurant, User
from .schemas import EvalProfile, Login, Signup

hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)
TOKEN_HOURS = 24


def now():
    return datetime.now(timezone.utc)


def session_scope():
    with SessionLocal() as session:
        yield session


def fail(code: int, message: str):
    raise HTTPException(status_code=code, detail=message)


def normalize_email(email: str):
    email = email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        fail(422, "Invalid email")
    return email


def check_city(session: Session, city: str, retry_disconnect: bool = False):
    query = select(Restaurant.city).where(Restaurant.city.ilike(city.strip())).limit(1)
    try:
        found = session.scalar(query)
    except OperationalError as exc:
        if not retry_disconnect or not transient_disconnect(exc):
            raise
        # Evaluation-token creation has not written anything yet. Discard the bad
        # connection and retry this read once; never retry a transaction commit.
        session.invalidate()
        try:
            found = session.scalar(query)
        except OperationalError as retry_exc:
            if not transient_disconnect(retry_exc):
                raise
            session.invalidate()
            raise HTTPException(status_code=503, detail="Database temporarily unavailable",
                                headers={"Retry-After": "5"}) from None
    if found is None:
        fail(422, "Unsupported city")
    return found


def issue_token(session: Session, user: User):
    raw = secrets.token_urlsafe(32)
    session.add(AuthToken(user_id=user.id, token_hash=hashlib.sha256(raw.encode()).hexdigest(), expires_at=now() + timedelta(hours=TOKEN_HOURS)))
    session.flush()
    return raw


def signup(session: Session, body: Signup):
    email = normalize_email(body.email)
    if session.scalar(select(User.id).where(User.email == email)):
        fail(409, "Email already registered")
    user = User(email=email, password_hash=hasher.hash(body.password), city=check_city(session, body.city), address=body.address,
                diet=body.diet, allergens=body.allergens, default_budget=body.budget)
    session.add(user)
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        fail(409, "Email already registered")
    token = issue_token(session, user)
    session.commit()
    return token


def login(session: Session, body: Login):
    user = session.scalar(select(User).where(User.email == normalize_email(body.email)))
    try:
        valid = bool(user) and hasher.verify(user.password_hash, body.password)
    except (VerifyMismatchError, VerificationError):
        valid = False
    if not valid:
        fail(401, "Invalid credentials")
    token = issue_token(session, user)
    session.commit()
    return token


def eval_token(session: Session, body: EvalProfile):
    city = check_city(session, body.city, retry_disconnect=True)
    allergens = [value.strip().lower() for value in body.allergens]
    if any(not value or len(value) > 50 for value in allergens):
        fail(422, "Invalid allergen")
    user = User(email=f"eval-{secrets.token_hex(16)}@example.invalid", password_hash=hasher.hash(secrets.token_urlsafe(32)),
                city=city, diet=body.diet, allergens=sorted(set(allergens)), default_budget=body.budget)
    session.add(user)
    session.flush()
    token = issue_token(session, user)
    session.commit()
    return token


def current_user(authorization: str | None = Header(default=None), session: Session = Depends(session_scope)):
    return authenticate_bearer(session, authorization)


def authenticate_bearer(session: Session, authorization: str | None):
    if not authorization or not authorization.startswith("Bearer "):
        fail(401, "Bearer token required")
    raw = authorization[7:]
    if not raw or len(raw) > 256:
        fail(401, "Invalid token")
    token = session.scalar(select(AuthToken).where(AuthToken.token_hash == hashlib.sha256(raw.encode()).hexdigest()))
    if token is None or token.revoked_at is not None or token.expires_at <= now():
        fail(401, "Invalid or expired token")
    user = session.get(User, token.user_id)
    if user is None:
        fail(401, "Invalid token")
    return user


def revoke(session: Session, authorization: str):
    raw = authorization[7:]
    token = session.scalar(select(AuthToken).where(AuthToken.token_hash == hashlib.sha256(raw.encode()).hexdigest()))
    if token:
        token.revoked_at = now()
        session.commit()
