"""Registered account sessions, recovery and email verification."""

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
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError

from quantengine import mail
from quantengine.db import Account, EmailVerification, LoginSession, PasswordReset, find_account, transaction

router = APIRouter(prefix="/auth", tags=["authentication"])
hasher = PasswordHasher()
dummy_hash = hasher.hash(secrets.token_urlsafe(32))
cookie_name = "qe_session"
RESET_MINUTES = 15
GUEST_SECONDS = 2 * 60 * 60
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


class Registration(Credentials):
    name: str = Field(min_length=1, max_length=60, pattern=r".*\S.*")
    accepted_terms: Literal[True]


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


def rate_limit(request, bucket, cap, *, seconds=900, identity=None):
    address = (
        identity
        or getattr(request.state, "trusted_client_ip", None)
        or (request.client.host if request.client else "unknown")
    )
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
            raise HTTPException(
                429,
                "Too many attempts. Try again later.",
                headers={"Retry-After": str(max(1, events[0] + seconds - now))},
            )
        events.append(now)


def public_profile(account):
    return {
        "email": account.email,
        "demo": account.demo,
        "profile": account.profile,
        "admin": account.admin,
        "workspace_id": account.id,
        "password_enabled": account.password is not None,
        "registration_open": not mail.restricted_demo(),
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


def eligible_account(account):
    return (
        account is not None
        and not account.demo
        and (not mail.restricted_demo() or account.profile.get("restricted_demo_access") is True)
    )


def current(db, request, *, write=False):
    token = request.cookies.get(cookie_name)
    if not token or len(token) > 64:
        raise HTTPException(401, "Sign in to access your workspace")
    login = db.get(LoginSession, digest(token))
    if login is None or login.expires <= timestamp():
        raise HTTPException(401, "Session expired. Sign in again.")
    account = find_account(db, login.account_id, write=write)
    guest = account is not None and account.demo and account.profile.get("guest_workspace") is True
    if not guest and (not eligible_account(account) or account.profile.get("email_verification_required")):
        raise HTTPException(401, "Sign in with a registered and verified account")
    return account


def require_account(request: Request):
    with transaction(request.app.state.engine) as db:
        current(db, request)


def validate_password(password, email):
    if len(password) < 12 or password.casefold() in email.casefold() or email.casefold() in password.casefold():
        raise HTTPException(422, "Use at least 12 characters and avoid using your email address")


def new_account(email, name, password=None, *, verification=False, mode=None):
    return Account(
        id=uuid4().hex,
        email=email.casefold(),
        password=password,
        profile={
            "name": name.strip(),
            "mode": mode or "beginner",
            "onboarding_required": True,
            "accepted_terms_at": timestamp(),
            "email_verification_required": verification,
        },
    )


def revoke_session(db, token):
    session = db.get(LoginSession, digest(token))
    if session is None:
        return
    account = db.get(Account, session.account_id)
    if account is not None and account.demo and account.profile.get("guest_workspace") is True:
        db.delete(account)
    else:
        db.delete(session)


def replace_session(db, request, response, account, remember=False):
    previous = request.cookies.get(cookie_name)
    if previous and len(previous) <= 64:
        revoke_session(db, previous)
    issue_session(db, response, account, 30 * 86400 if remember else 86400, remember)


@router.post("/register", status_code=201)
def register(data: Registration, request: Request, response: Response, background: BackgroundTasks):
    if mail.restricted_demo():
        raise HTTPException(403, "Registration is closed for the restricted demo")
    rate_limit(request, "register", 30)
    validate_password(data.password, data.email)
    mailbox = mail.configuration()
    needs_verification = mailbox is not None
    account = new_account(
        data.email, data.name, hasher.hash(data.password), verification=needs_verification, mode=data.mode
    )
    token = secrets.token_urlsafe(32)
    try:
        with transaction(request.app.state.engine, write=True) as db:
            db.add(account)
            db.flush()
            if needs_verification:
                db.add(EmailVerification(account_id=account.id, token=digest(token), expires=timestamp() + 86400))
            else:
                replace_session(db, request, response, account)
    except IntegrityError as exc:
        raise HTTPException(409, "This email is already registered") from exc
    if needs_verification:
        background.add_task(mail.send_verification, mailbox, account.email, token)
        return {"verification_required": True}
    return public_profile(account)


@router.post("/login")
def login(data: Credentials, request: Request, response: Response):
    rate_limit(request, "login", 20)
    with transaction(request.app.state.engine, write=True) as db:
        account = db.scalar(select(Account).where(Account.email == data.email.casefold()).with_for_update())
        try:
            hasher.verify(account.password if account and account.password else dummy_hash, data.password)
        except VerificationError as exc:
            raise HTTPException(401, "Invalid email or password") from exc
        if not eligible_account(account) or account.password is None:
            raise HTTPException(401, "Invalid email or password")
        if account.profile.get("email_verification_required"):
            raise HTTPException(403, "Verify your email before signing in")
        if data.mode is not None and not account.profile.get("onboarding_required"):
            select_mode(account, data.mode)
        replace_session(db, request, response, account, data.remember)
        return public_profile(account)


@router.post("/demo", status_code=201)
def demo(request: Request, response: Response):
    with transaction(request.app.state.engine) as db:
        try:
            active = current(db, request)
        except HTTPException as exc:
            if exc.status_code != 401:
                raise
        else:
            return public_profile(active)
    rate_limit(request, "guest-per-address", 8, seconds=3600)
    rate_limit(request, "guest-all", 35, seconds=60, identity="all-visitors")
    now = timestamp()
    with transaction(request.app.state.engine, write=True) as db:
        if request.app.state.engine.dialect.name == "postgresql":
            # Serialize demo capacity checks across application processes.
            db.execute(text("SELECT pg_advisory_xact_lock(20061130)"))
        active_count = db.scalar(
            select(func.count())
            .select_from(LoginSession)
            .join(Account, Account.id == LoginSession.account_id)
            .where(
                Account.demo.is_(True),
                Account.profile["guest_workspace"].as_boolean().is_(True),
                LoginSession.expires > now,
            )
        )
        if active_count >= 300:
            raise HTTPException(503, "The demo is at capacity. Please try again later.")
        expired = (
            select(Account.id)
            .join(LoginSession, LoginSession.account_id == Account.id)
            .where(
                Account.demo.is_(True),
                Account.profile["guest_workspace"].as_boolean().is_(True),
                LoginSession.expires <= now,
            )
            .limit(50)
        )
        active_session = select(LoginSession.token).where(
            LoginSession.account_id == Account.id, LoginSession.expires > now
        )
        db.execute(delete(Account).where(Account.id.in_(expired), ~active_session.exists()))
        account = Account(
            id=uuid4().hex,
            demo=True,
            profile={"name": "Guest", "mode": "beginner", "guest_workspace": True},
        )
        db.add(account)
        db.flush()
        issue_session(db, response, account, GUEST_SECONDS, persistent=True)
        return public_profile(account)


@router.get("/me")
def me(request: Request):
    with transaction(request.app.state.engine) as db:
        return public_profile(current(db, request))


def select_mode(account, mode: WorkspaceMode):
    account.profile = {**account.profile, "mode": mode, "onboarding_required": False}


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
        account.profile = {**account.profile, **data.model_dump()}
        account.profile["starting_capital"] = account.starting_cash // 100
        return public_profile(account)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response):
    token = request.cookies.get(cookie_name)
    if token and len(token) <= 64:
        with transaction(request.app.state.engine, write=True) as db:
            revoke_session(db, token)
    response.delete_cookie(cookie_name, path="/", secure=os.getenv("QUANTENGINE_SECURE_COOKIE") == "1")


@router.delete("/me", status_code=204)
def delete_account(data: Credentials, request: Request, response: Response):
    rate_limit(request, "delete", 6)
    with transaction(request.app.state.engine, write=True) as db:
        account = current(db, request, write=True)
        if not account.password or data.email.casefold() != account.email:
            raise HTTPException(403, "Confirm your current email and password")
        try:
            hasher.verify(account.password, data.password)
        except VerificationError as exc:
            raise HTTPException(403, "Confirm your current email and password") from exc
        db.delete(account)
    response.delete_cookie(cookie_name, path="/", secure=os.getenv("QUANTENGINE_SECURE_COOKIE") == "1")


@router.get("/integrations")
def integrations():
    from quantengine.oauth import oauth_config

    email_available = mail.configuration() is not None
    return {
        "google": oauth_config("google") is not None,
        "github": oauth_config("github") is not None,
        "email_verification": email_available,
        "password_reset": email_available,
        "two_factor": False,
        "restricted_demo": mail.restricted_demo(),
    }


class RecoveryEmail(BaseModel):
    email: EmailStr


class RecoveryPassword(BaseModel):
    token: str = Field(pattern=r"^[a-zA-Z0-9_-]{43}$")
    password: str = Field(min_length=12, max_length=128)


def prepare_reset(engine, mailbox, email):
    token = secrets.token_urlsafe(32)
    hashed = digest(token)
    with transaction(engine, write=True) as db:
        account = db.scalar(
            select(Account).where(Account.email == email, Account.demo.is_(False)).with_for_update()
        )
        if account is None:
            return
        now = timestamp()
        db.execute(delete(PasswordReset).where(PasswordReset.expires <= now))
        db.add(PasswordReset(token=hashed, account_id=account.id, expires=now + RESET_MINUTES * 60))
    if not mail.send_reset(mailbox, account.email, token, RESET_MINUTES):
        with transaction(engine, write=True) as db:
            db.execute(delete(PasswordReset).where(PasswordReset.token == hashed))


@router.post("/password/request", status_code=202)
def request_recovery(data: RecoveryEmail, request: Request, background: BackgroundTasks):
    mailbox = mail.configuration()
    if mailbox is None:
        raise HTTPException(503, "Password recovery email is not configured on this server")
    rate_limit(request, "recovery-ip", 10)
    address = data.email.casefold()
    rate_limit(request, "recovery-address", 3, identity=digest(address))
    # Send outside the response path for both registered and unregistered addresses.
    background.add_task(prepare_reset, request.app.state.engine, mailbox, address)
    return {"message": "If an account exists and email delivery succeeds, a reset link will arrive shortly."}


@router.post("/password/reset", status_code=204)
def reset_password(data: RecoveryPassword, request: Request, response: Response, background: BackgroundTasks):
    if mail.restricted_demo():
        raise HTTPException(403, "Password recovery is unavailable for the restricted demo")
    rate_limit(request, "reset", 10)
    hashed = digest(data.token)
    with transaction(request.app.state.engine, write=True) as db:
        account_id = db.scalar(select(PasswordReset.account_id).where(PasswordReset.token == hashed))
        account = find_account(db, account_id, write=True) if account_id else None
        token = db.get(PasswordReset, hashed)
        if token is None or token.expires <= timestamp() or account is None:
            raise HTTPException(400, "This reset link has expired or has already been used")
        validate_password(data.password, account.email)
        account.password = hasher.hash(data.password)
        db.execute(delete(PasswordReset).where(PasswordReset.account_id == account.id))
        db.execute(delete(LoginSession).where(LoginSession.account_id == account.id))
    response.delete_cookie(cookie_name, path="/", secure=os.getenv("QUANTENGINE_SECURE_COOKIE") == "1")
    if mailbox := mail.configuration():
        background.add_task(mail.send_password_changed, mailbox, account.email)


class VerificationToken(BaseModel):
    token: str = Field(pattern=r"^[a-zA-Z0-9_-]{43}$")


@router.post("/verification/resend", status_code=202)
def resend_verification(data: RecoveryEmail, request: Request, background: BackgroundTasks):
    rate_limit(request, "verification-resend", 6)
    mailbox = mail.configuration()
    if mailbox is None:
        raise HTTPException(503, "Verification email is not configured")
    token = secrets.token_urlsafe(32)
    target = None
    with transaction(request.app.state.engine, write=True) as db:
        account = db.scalar(select(Account).where(Account.email == data.email.casefold()).with_for_update())
        if account and account.profile.get("email_verification_required"):
            target = account.email
            db.merge(EmailVerification(account_id=account.id, token=digest(token), expires=timestamp() + 86400))
    if target:
        background.add_task(mail.send_verification, mailbox, target, token)
    return {"message": "If verification is required, a new link will be sent."}


@router.post("/verification/confirm", status_code=204)
def verify_email(data: VerificationToken, request: Request, background: BackgroundTasks):
    if mail.restricted_demo():
        raise HTTPException(403, "Email verification is unavailable for the restricted demo")
    rate_limit(request, "verification-confirm", 15)
    with transaction(request.app.state.engine, write=True) as db:
        hashed = digest(data.token)
        owner = db.scalar(select(EmailVerification.account_id).where(EmailVerification.token == hashed))
        account = find_account(db, owner, write=True) if owner else None
        verification = db.get(EmailVerification, owner) if owner else None
        if not account or not verification or verification.token != hashed or verification.expires <= timestamp():
            raise HTTPException(400, "This verification link has expired or has already been used")
        account.profile = {
            **account.profile,
            "email_verification_required": False,
            "email_verified_at": timestamp(),
        }
        db.delete(verification)
    if mailbox := mail.configuration():
        background.add_task(mail.send_welcome, mailbox, account.email, account.profile.get("name") or "Analyst")


class PasswordChange(BaseModel):
    current: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=12, max_length=128)


@router.post("/password/change", status_code=204)
def change_password(data: PasswordChange, request: Request, response: Response, background: BackgroundTasks):
    rate_limit(request, "password-change", 8)
    with transaction(request.app.state.engine, write=True) as db:
        account = current(db, request, write=True)
        try:
            hasher.verify(account.password or dummy_hash, data.current)
        except VerificationError as exc:
            raise HTTPException(403, "The current password is incorrect") from exc
        if not account.password:
            raise HTTPException(403, "Use email recovery to set a password for this account")
        validate_password(data.password, account.email)
        account.password = hasher.hash(data.password)
        db.execute(delete(PasswordReset).where(PasswordReset.account_id == account.id))
        db.execute(delete(LoginSession).where(LoginSession.account_id == account.id))
        issue_session(db, response, account, 86400, False)
    if mailbox := mail.configuration():
        background.add_task(mail.send_password_changed, mailbox, account.email)
