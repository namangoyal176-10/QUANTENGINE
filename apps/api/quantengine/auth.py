"""Cookie sessions with server-side revocation and isolated demo identities."""

import hashlib
import os
import secrets
import time
from collections import OrderedDict, deque
from threading import Lock
from typing import Literal
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from quantengine.db import Account, Fill, LoginSession, find_account, transaction

router = APIRouter(prefix="/auth", tags=["authentication"])
hasher = PasswordHasher()
dummy_hash = hasher.hash(secrets.token_urlsafe(32))
cookie_name = "qe_session"
limits = OrderedDict()
limits_lock = Lock()


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    remember: bool = False


class Profile(BaseModel):
    name: str = Field(min_length=1, max_length=60, pattern=r".*\S.*")
    experience: Literal["new", "intermediate", "advanced"]
    mode: Literal["beginner", "professional"]
    objective: str = Field(min_length=1, max_length=120)
    interests: str = Field(default="", max_length=120)
    market: Literal["NSE cash equities"] = "NSE cash equities"
    style: Literal["exploring", "swing", "position"] = "exploring"
    risk_pct: float = Field(default=1, gt=0, le=10)
    starting_capital: int = Field(default=100000, ge=1000, le=10000000)
    notifications: bool = True


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def timestamp():
    return int(time.time())


def rate_limit(request, bucket, cap, *, seconds=900):
    address = request.client.host if request.client else "unknown"
    now = timestamp()
    with limits_lock:
        key = (bucket, address)
        events = limits.setdefault(key, deque())
        limits.move_to_end(key)
        while len(limits) > 4096:
            limits.popitem(last=False)
        while events and now - events[0] >= seconds:
            events.popleft()
        if len(events) >= cap:
            raise HTTPException(429, "Too many attempts. Try again later.")
        events.append(now)


def public_profile(account):
    return {"email": account.email, "demo": account.demo, "profile": account.profile, "admin": account.admin}


def issue_session(db, response, account, max_age, persistent):
    token = secrets.token_urlsafe(32)
    db.add(LoginSession(token=digest(token), account_id=account.id, expires=timestamp() + max_age))
    response.set_cookie(
        cookie_name,
        token,
        max_age=max_age if persistent else None,
        httponly=True,
        secure=os.getenv("QUANTENGINE_SECURE_COOKIE") == "1",
        samesite="lax",
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"


def current(db, request, *, write=False):
    token = request.cookies.get(cookie_name)
    if not token or len(token) > 64:
        raise HTTPException(401, "Open a demo or sign in")
    login = db.get(LoginSession, digest(token))
    if login is None or login.expires <= timestamp():
        raise HTTPException(401, "Session expired. Open a demo or sign in.")
    account = find_account(db, login.account_id, write=write)
    if account is None:
        raise HTTPException(401, "Session expired")
    return account


@router.post("/register", status_code=201)
def register(data: Credentials, request: Request, response: Response):
    rate_limit(request, "register", 12)
    if len(data.password) < 12 or data.password.casefold() in data.email.casefold():
        raise HTTPException(422, "Use at least 12 characters and avoid using your email address")
    account = Account(id=uuid4().hex, email=data.email.casefold(), password=hasher.hash(data.password))
    try:
        with transaction(request.app.state.engine, write=True) as db:
            db.add(account)
            db.flush()
            issue_session(db, response, account, 86400, False)
    except IntegrityError as exc:
        raise HTTPException(409, "This email is already registered") from exc
    return public_profile(account)


@router.post("/login")
def login(data: Credentials, request: Request, response: Response):
    rate_limit(request, "login", 20)
    with transaction(request.app.state.engine) as db:
        account = db.scalar(select(Account).where(Account.email == data.email.casefold()))
        try:
            hasher.verify(account.password if account else dummy_hash, data.password)
        except VerificationError as exc:
            raise HTTPException(401, "Invalid email or password") from exc
        if account is None:
            raise HTTPException(401, "Invalid email or password")
        issue_session(db, response, account, 30 * 86400 if data.remember else 86400, data.remember)
        return public_profile(account)


@router.post("/demo")
def demo(request: Request, response: Response):
    rate_limit(request, "demo", 30)
    with transaction(request.app.state.engine, write=True) as db:
        try:
            existing = current(db, request)
            if existing.demo:
                return public_profile(existing)
            raise HTTPException(409, "Sign out before opening a separate demo")
        except HTTPException as exc:
            if exc.status_code != 401:
                raise
        expired = (
            select(Account.id)
            .where(Account.demo.is_(True))
            .where(
                ~select(LoginSession.token)
                .where(LoginSession.account_id == Account.id, LoginSession.expires > timestamp())
                .exists()
            )
        )
        db.execute(delete(Account).where(Account.id.in_(expired)))
        account = Account(id=uuid4().hex, demo=True, profile={"name": "Demo analyst", "mode": "professional"})
        db.add(account)
        db.flush()
        issue_session(db, response, account, 8 * 3600, False)
        return public_profile(account)


@router.get("/me")
def me(request: Request):
    with transaction(request.app.state.engine) as db:
        return public_profile(current(db, request))


@router.put("/me")
def update_profile(data: Profile, request: Request):
    with transaction(request.app.state.engine, write=True) as db:
        account = current(db, request, write=True)
        has_orders = db.scalar(select(Fill.key).where(Fill.account_id == account.id).limit(1))
        if has_orders is None and not account.demo:
            account.starting_cash = account.cash = data.starting_capital * 100
        account.profile = data.model_dump()
        account.profile["starting_capital"] = account.starting_cash // 100
        return public_profile(account)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response):
    token = request.cookies.get(cookie_name)
    if token and len(token) <= 64:
        with transaction(request.app.state.engine, write=True) as db:
            db.execute(delete(LoginSession).where(LoginSession.token == digest(token)))
    response.delete_cookie(cookie_name, path="/", secure=os.getenv("QUANTENGINE_SECURE_COOKIE") == "1")


@router.delete("/me", status_code=204)
def delete_account(data: Credentials, request: Request, response: Response):
    rate_limit(request, "delete", 6)
    with transaction(request.app.state.engine, write=True) as db:
        account = current(db, request, write=True)
        if account.demo or data.email.casefold() != account.email:
            raise HTTPException(403, "Confirm your current email and password")
        try:
            hasher.verify(account.password, data.password)
        except VerificationError as exc:
            raise HTTPException(403, "Confirm your current email and password") from exc
        db.delete(account)
    response.delete_cookie(cookie_name, path="/", secure=os.getenv("QUANTENGINE_SECURE_COOKIE") == "1")


@router.get("/integrations")
def integrations():
    return {
        "google": False,
        "github": False,
        "email_verification": False,
        "password_reset": False,
        "two_factor": False,
    }
