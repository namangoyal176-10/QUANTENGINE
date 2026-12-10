"""Cookie sessions with server-side revocation and isolated demo identities."""

import hashlib
import os
import secrets
import smtplib
import ssl
import time
from collections import OrderedDict, deque
from email.message import EmailMessage
from threading import Lock
from typing import Literal
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from quantengine.db import Account, Fill, LoginSession, PaperIntent, PasswordReset, find_account, transaction

router = APIRouter(prefix="/auth", tags=["authentication"])
hasher = PasswordHasher()
dummy_hash = hasher.hash(secrets.token_urlsafe(32))
cookie_name = "qe_session"
limits = OrderedDict()
limits_lock = Lock()


WorkspaceMode = Literal["beginner", "professional"]


class ModeSelection(BaseModel):
    mode: WorkspaceMode | None = None


class ModeUpdate(BaseModel):
    mode: WorkspaceMode


class Credentials(ModeSelection):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    remember: bool = False


class Profile(BaseModel):
    name: str = Field(min_length=1, max_length=60, pattern=r".*\S.*")
    experience: Literal["new", "intermediate", "advanced"]
    mode: WorkspaceMode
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
    return {
        "email": account.email,
        "demo": account.demo,
        "profile": account.profile,
        "admin": account.admin,
        "workspace_id": None if account.demo else account.id,
    }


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
    account = Account(
        id=uuid4().hex,
        email=data.email.casefold(),
        password=hasher.hash(data.password),
        profile={"mode": data.mode or "beginner"},
    )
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
    with transaction(request.app.state.engine, write=True) as db:
        account = db.scalar(select(Account).where(Account.email == data.email.casefold()).with_for_update())
        try:
            hasher.verify(account.password if account else dummy_hash, data.password)
        except VerificationError as exc:
            raise HTTPException(401, "Invalid email or password") from exc
        if account is None:
            raise HTTPException(401, "Invalid email or password")
        if data.mode is not None:
            select_mode(account, data.mode)
        issue_session(db, response, account, 30 * 86400 if data.remember else 86400, data.remember)
        return public_profile(account)


@router.post("/demo")
def demo(request: Request, response: Response, data: ModeSelection | None = None):
    rate_limit(request, "demo", 30)
    with transaction(request.app.state.engine, write=True) as db:
        try:
            existing = current(db, request, write=True)
            if existing.demo:
                if data and data.mode is not None:
                    select_mode(existing, data.mode)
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
        account = Account(
            id=uuid4().hex,
            demo=True,
            profile={"name": "Demo analyst", "mode": (data.mode if data else None) or "professional"},
        )
        db.add(account)
        db.flush()
        issue_session(db, response, account, 8 * 3600, False)
        return public_profile(account)


@router.get("/me")
def me(request: Request):
    with transaction(request.app.state.engine) as db:
        return public_profile(current(db, request))


def select_mode(account, mode: WorkspaceMode):
    account.profile = {**account.profile, "mode": mode}


@router.put("/mode")
def update_mode(data: ModeUpdate, request: Request):
    rate_limit(request, "workspace-mode", 80, seconds=60)
    with transaction(request.app.state.engine, write=True) as db:
        account = current(db, request, write=True)
        select_mode(account, data.mode)
        return public_profile(account)


@router.put("/me")
def update_profile(data: Profile, request: Request):
    with transaction(request.app.state.engine, write=True) as db:
        account = current(db, request, write=True)
        has_orders = db.scalar(select(Fill.key).where(Fill.account_id == account.id).limit(1))
        has_pending = db.scalar(
            select(PaperIntent.key)
            .where(PaperIntent.account_id == account.id, PaperIntent.status == "open")
            .limit(1)
        )
        if has_orders is None and has_pending is None and not account.demo:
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
        "password_reset": recovery_configured(),
        "two_factor": False,
    }


class RecoveryEmail(BaseModel):
    email: EmailStr


class RecoveryPassword(BaseModel):
    token: str = Field(pattern=r"^[a-zA-Z0-9_-]{43}$")
    password: str = Field(min_length=12, max_length=128)


def recovery_configured():
    return all(
        os.getenv(name)
        for name in (
            "QUANTENGINE_SMTP_HOST",
            "QUANTENGINE_SMTP_FROM",
            "QUANTENGINE_PUBLIC_ORIGIN",
        )
    )


def send_recovery(email, token):
    host = os.environ["QUANTENGINE_SMTP_HOST"]
    sender = os.environ["QUANTENGINE_SMTP_FROM"]
    origin = os.environ["QUANTENGINE_PUBLIC_ORIGIN"].rstrip("/")
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = sender, email, "Reset your QuantEngine password"
    message.set_content(
        f"Use this link within 30 minutes to reset your QuantEngine password:\n"
        f"{origin}/reset-password#token={token}\n"
        "If you did not request a reset, you can ignore this message."
    )
    with smtplib.SMTP_SSL(
        host, int(os.getenv("QUANTENGINE_SMTP_PORT", "465")), timeout=8, context=ssl.create_default_context()
    ) as smtp:
        if user := os.getenv("QUANTENGINE_SMTP_USER"):
            smtp.login(user, os.environ["QUANTENGINE_SMTP_PASSWORD"])
        smtp.send_message(message)


@router.post("/password/request", status_code=202)
def request_recovery(data: RecoveryEmail, request: Request):
    rate_limit(request, "recovery", 6)
    if not recovery_configured():
        raise HTTPException(503, "Password recovery email is not configured on this server")
    token = secrets.token_urlsafe(32)
    target = None
    with transaction(request.app.state.engine, write=True) as db:
        account = db.scalar(select(Account).where(Account.email == data.email.casefold()).with_for_update())
        if account:
            target = account.email
            db.execute(
                delete(PasswordReset).where(
                    (PasswordReset.account_id == account.id) | (PasswordReset.expires <= timestamp())
                )
            )
            db.add(PasswordReset(token=digest(token), account_id=account.id, expires=timestamp() + 1800))
    if target:
        try:
            send_recovery(target, token)
        except (OSError, smtplib.SMTPException, ValueError, KeyError):
            # Keep the response identical for registered and unknown addresses.
            with transaction(request.app.state.engine, write=True) as db:
                db.execute(delete(PasswordReset).where(PasswordReset.token == digest(token)))
    return {
        "message": "If the address is registered and email delivery succeeds, a reset link will arrive shortly."
    }


@router.post("/password/reset", status_code=204)
def reset_password(data: RecoveryPassword, request: Request, response: Response):
    rate_limit(request, "reset", 10)
    hashed = digest(data.token)
    with transaction(request.app.state.engine, write=True) as db:
        account_id = db.scalar(select(PasswordReset.account_id).where(PasswordReset.token == hashed))
        account = find_account(db, account_id, write=True) if account_id else None
        token = db.get(PasswordReset, hashed)
        if token is None or token.expires <= timestamp() or account is None:
            raise HTTPException(400, "This reset link has expired or has already been used")
        if data.password.casefold() in account.email.casefold():
            raise HTTPException(422, "Choose a password that does not use your email address")
        account.password = hasher.hash(data.password)
        db.execute(delete(PasswordReset).where(PasswordReset.account_id == account.id))
        db.execute(delete(LoginSession).where(LoginSession.account_id == account.id))
    response.delete_cookie(cookie_name, path="/", secure=os.getenv("QUANTENGINE_SECURE_COOKIE") == "1")
