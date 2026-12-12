"""Optional Google and GitHub authorization code flows for verified identities."""

import base64
import hashlib
import os
import secrets
from hmac import compare_digest
from typing import Literal
from urllib.parse import urlencode, urlsplit

import httpx
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from quantengine import mail
from quantengine.auth import digest, new_account, rate_limit, replace_session, timestamp
from quantengine.db import Account, OAuthAttempt, OAuthIdentity, transaction

router = APIRouter(prefix="/auth/oauth", tags=["authentication"])
Provider = Literal["google", "github"]
ENDPOINTS = {
    "google": (
        "https://accounts.google.com/o/oauth2/v2/auth",
        "https://oauth2.googleapis.com/token",
        "openid email profile",
    ),
    "github": (
        "https://github.com/login/oauth/authorize",
        "https://github.com/login/oauth/access_token",
        "read:user user:email",
    ),
}
email_type = TypeAdapter(EmailStr)


def oauth_config(provider):
    if mail.restricted_demo():
        return None
    prefix = f"QUANTENGINE_{provider.upper()}"
    client_id = os.getenv(f"{prefix}_CLIENT_ID", "").strip()
    secret = os.getenv(f"{prefix}_CLIENT_SECRET", "").strip()
    origin = os.getenv("QUANTENGINE_PUBLIC_ORIGIN", "").rstrip("/")
    try:
        parsed = urlsplit(origin)
    except ValueError:
        return None
    if (
        not (client_id and secret and parsed.hostname)
        or parsed.path
        or parsed.query
        or parsed.fragment
        or parsed.username
    ):
        return None
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1")
    ):
        return None
    if parsed.scheme == "https" and os.getenv("QUANTENGINE_SECURE_COOKIE") != "1":
        return None
    return client_id, secret, f"{origin}/api/auth/oauth/{provider}/callback"


def flow_cookie(provider):
    return f"qe_oauth_{provider}"


def bind_digest(state, browser, terms):
    return digest(f"{state}:{browser}:{terms}")


def authorization_error(key):
    return RedirectResponse(f"/login?oauth_error={key}", status_code=303)


@router.get("/{provider}/start")
def start(provider: Provider, request: Request, accepted_terms: bool = False):
    rate_limit(request, "oauth-start", 20, seconds=300)
    config = oauth_config(provider)
    if not config:
        raise HTTPException(404, "This sign-in provider is not configured")
    client_id, _, callback = config
    authorize, _, scopes = ENDPOINTS[provider]
    state = secrets.token_urlsafe(32)
    browser = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(40)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    with transaction(request.app.state.engine, write=True) as db:
        db.execute(delete(OAuthAttempt).where(OAuthAttempt.expires <= timestamp()))
        db.add(
            OAuthAttempt(
                state=bind_digest(state, browser, int(accepted_terms)),
                provider=provider,
                verifier=verifier,
                expires=timestamp() + 600,
            )
        )
    params = urlencode(
        {
            "client_id": client_id,
            "redirect_uri": callback,
            "scope": scopes,
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "response_type": "code",
        }
    )
    response = RedirectResponse(f"{authorize}?{params}", status_code=303)
    response.set_cookie(
        flow_cookie(provider),
        f"{state}.{browser}.{int(accepted_terms)}",
        path="/api/auth/oauth",
        httponly=True,
        samesite="lax",
        secure=callback.startswith("https://"),
        max_age=600,
    )
    return response


def verified_identity(provider, config, code, verifier):
    client_id, secret, callback = config
    _, token_url, _ = ENDPOINTS[provider]
    with httpx.Client(timeout=8, headers={"Accept": "application/json"}) as client:
        token = (
            client.post(
                token_url,
                data={
                    "client_id": client_id,
                    "client_secret": secret,
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": callback,
                    "code_verifier": verifier,
                },
            )
            .raise_for_status()
            .json()["access_token"]
        )
        client.headers["Authorization"] = f"Bearer {token}"
        if provider == "google":
            info = client.get("https://openidconnect.googleapis.com/v1/userinfo").raise_for_status().json()
            if info.get("email_verified") is not True:
                raise ValueError("Email is unverified")
            address, subject = info["email"], info["sub"]
        else:
            info = client.get("https://api.github.com/user").raise_for_status().json()
            emails = client.get("https://api.github.com/user/emails").raise_for_status().json()
            address = next(
                item["email"] for item in emails if item.get("primary") is True and item.get("verified") is True
            )
            subject = str(info["id"])
        email = email_type.validate_python(address).casefold()
        if not subject or len(subject) > 255:
            raise ValueError("Invalid provider subject")
        name = (info.get("name") or email.split("@")[0]).strip()[:60] or "Analyst"
        return subject, email, name


@router.get("/{provider}/callback")
def complete(provider: Provider, request: Request, background: BackgroundTasks, state: str = "", code: str = ""):
    rate_limit(request, "oauth-callback", 20, seconds=300)
    config = oauth_config(provider)
    cookie = request.cookies.get(flow_cookie(provider), "").split(".")
    if not config or len(cookie) != 3 or len(state) != 43 or not compare_digest(cookie[0], state):
        return authorization_error("invalid")
    saved_state = bind_digest(state, cookie[1], cookie[2])
    with transaction(request.app.state.engine, write=True) as db:
        flow = db.scalar(select(OAuthAttempt).where(OAuthAttempt.state == saved_state).with_for_update())
        if not flow or flow.provider != provider or flow.expires <= timestamp():
            return authorization_error("invalid")
        verifier = flow.verifier
        db.delete(flow)
    if not 1 <= len(code) <= 2048:
        return authorization_error("cancelled")
    try:
        subject, email, name = verified_identity(provider, config, code, verifier)
        with transaction(request.app.state.engine, write=True) as db:
            identity = db.get(OAuthIdentity, (provider, subject))
            is_new = identity is None
            if identity:
                account = db.get(Account, identity.account_id)
            else:
                if db.scalar(select(Account.id).where(Account.email == email)):
                    return authorization_error("existing")
                if cookie[2] != "1":
                    return authorization_error("register")
                account = new_account(email, name)
                db.add(account)
                db.flush()
                db.add(OAuthIdentity(provider=provider, subject=subject, account_id=account.id))
            if not account or account.demo:
                return authorization_error("invalid")
            mode = "professional" if account.profile.get("mode") == "professional" else "beginner"
            target = "/onboarding" if account.profile.get("onboarding_required") else f"/terminal/{mode}"
            response = RedirectResponse(target, status_code=303)
            replace_session(db, request, response, account)
    except (httpx.HTTPError, IntegrityError, KeyError, StopIteration, TypeError, ValidationError, ValueError):
        return authorization_error("invalid")
    if is_new and (mailbox := mail.configuration()):
        background.add_task(mail.send_welcome, mailbox, email, name)
    response.delete_cookie(flow_cookie(provider), path="/api/auth/oauth", secure=config[2].startswith("https://"))
    return response
