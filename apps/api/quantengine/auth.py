"""Registered account sessions, recovery and email verification."""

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

from quantengine.db import Account, EmailVerification, LoginSession, PasswordReset, find_account, transaction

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
        "workspace_id": account.id,
        "password_enabled": account.password is not None,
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
        raise HTTPException(401, "Sign in to access your workspace")
    login = db.get(LoginSession, digest(token))
    if login is None or login.expires <= timestamp():
        raise HTTPException(401, "Session expired. Sign in again.")
    account = find_account(db, login.account_id, write=write)
    if account is None or account.demo or account.profile.get("email_verification_required"):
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


def replace_session(db, request, response, account, remember=False):
    previous = request.cookies.get(cookie_name)
    if previous and len(previous) <= 64:
        db.execute(delete(LoginSession).where(LoginSession.token == digest(previous)))
    issue_session(db, response, account, 30 * 86400 if remember else 86400, remember)


@router.post("/register", status_code=201)
def register(data: Registration, request: Request, response: Response):
    rate_limit(request, "register", 30)
    validate_password(data.password, data.email)
    needs_verification = recovery_configured()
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
        deliver_verification(account.email, token)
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
        if account is None or account.demo or account.password is None:
            raise HTTPException(401, "Invalid email or password")
        if account.profile.get("email_verification_required"):
            raise HTTPException(403, "Verify your email before signing in")
        if data.mode is not None and not account.profile.get("onboarding_required"):
            select_mode(account, data.mode)
        replace_session(db, request, response, account, data.remember)
        return public_profile(account)


@router.post("/demo", status_code=410)
def demo():
    raise HTTPException(410, "Guest access has ended. Create an account or sign in.")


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
            db.execute(delete(LoginSession).where(LoginSession.token == digest(token)))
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

    return {
        "google": oauth_config("google") is not None,
        "github": oauth_config("github") is not None,
        "email_verification": recovery_configured(),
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
    send_account_mail(email, "Reset your QuantEngine password", "reset-password", token, "30 minutes")


def send_account_mail(email, subject, path, token, validity):
    host = os.environ["QUANTENGINE_SMTP_HOST"]
    sender = os.environ["QUANTENGINE_SMTP_FROM"]
    origin = os.environ["QUANTENGINE_PUBLIC_ORIGIN"].rstrip("/")
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = sender, email, subject
    message.set_content(
        f"{subject} using this link within {validity}.\n"
        f"{origin}/{path}#token={token}\n"
        "If you did not request this change, you can ignore this message."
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
        validate_password(data.password, account.email)
        account.password = hasher.hash(data.password)
        db.execute(delete(PasswordReset).where(PasswordReset.account_id == account.id))
        db.execute(delete(LoginSession).where(LoginSession.account_id == account.id))
    response.delete_cookie(cookie_name, path="/", secure=os.getenv("QUANTENGINE_SECURE_COOKIE") == "1")


def deliver_verification(email, token):
    try:
        send_account_mail(email, "Verify your QuantEngine email", "verify-email", token, "24 hours")
    except (OSError, smtplib.SMTPException, ValueError, KeyError):
        pass


class VerificationToken(BaseModel):
    token: str = Field(pattern=r"^[a-zA-Z0-9_-]{43}$")


@router.post("/verification/resend", status_code=202)
def resend_verification(data: RecoveryEmail, request: Request):
    rate_limit(request, "verification-resend", 6)
    if not recovery_configured():
        raise HTTPException(503, "Verification email is not configured")
    token = secrets.token_urlsafe(32)
    target = None
    with transaction(request.app.state.engine, write=True) as db:
        account = db.scalar(select(Account).where(Account.email == data.email.casefold()).with_for_update())
        if account and account.profile.get("email_verification_required"):
            target = account.email
            db.merge(EmailVerification(account_id=account.id, token=digest(token), expires=timestamp() + 86400))
    if target:
        deliver_verification(target, token)
    return {"message": "If verification is required, a new link will be sent."}


@router.post("/verification/confirm", status_code=204)
def verify_email(data: VerificationToken, request: Request):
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


class PasswordChange(BaseModel):
    current: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=12, max_length=128)


@router.post("/password/change", status_code=204)
def change_password(data: PasswordChange, request: Request, response: Response):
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
