"""QuantEngine ASGI application."""

import os
from hmac import compare_digest
from ipaddress import ip_address
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text

from quantengine import auth, forecasts, live_dashboard, mail, market_workspace, oauth, paper, research, workspace
from quantengine.db import engine


def create_app(database=engine):
    app = FastAPI(title="QuantEngine AI", version="0.1.0", openapi_url=None)
    app.state.engine = database
    origins = {
        origin.strip()
        for origin in os.getenv("QUANTENGINE_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
    }

    proxy_secret = os.getenv("QUANTENGINE_PROXY_SECRET", "").strip()
    if os.getenv("QUANTENGINE_DEPLOYMENT") == "production":
        origin = os.getenv("QUANTENGINE_PUBLIC_ORIGIN", "").strip().rstrip("/")
        url = urlsplit(origin)
        if (
            database.dialect.name != "postgresql"
            or os.getenv("QUANTENGINE_SECURE_COOKIE") != "1"
            or len(proxy_secret) < 32
            or url.scheme != "https"
            or not url.hostname
            or url.hostname in ("localhost", "127.0.0.1", "::1")
            or url.username is not None
            or url.path
            or url.query
            or url.fragment
            or origin not in origins
            or any(urlsplit(value).scheme != "https" for value in origins)
        ):
            raise RuntimeError(
                "Production requires PostgreSQL, a gateway secret, secure cookies and an HTTPS public origin"
            )

        if not mail.restricted_demo():
            if auth.oauth_only_signup():
                if not any(oauth.oauth_config(provider) for provider in oauth.ENDPOINTS):
                    raise RuntimeError("Provider signup requires a configured OAuth client and HTTPS callback")
            else:
                mailbox = mail.configuration()
                if mailbox is None or mailbox.origin != origin:
                    raise RuntimeError("Production email requires a configured sender and matching HTTPS origin")

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, error: RequestValidationError):
        fields = [{"loc": item["loc"], "type": item["type"], "msg": item["msg"]} for item in error.errors()]
        return JSONResponse({"detail": fields}, status_code=422)

    @app.middleware("http")
    async def secure_requests(request: Request, call_next):
        if proxy_secret and request.url.path != "/health":
            supplied = request.headers.get("x-quantengine-proxy", "")
            if not compare_digest(supplied.encode(), proxy_secret.encode()):
                return JSONResponse({"detail": "Request must use the QuantEngine gateway"}, status_code=403)
            forwarded = request.headers.get("x-quantengine-client-ip")
            if forwarded:
                try:
                    request.state.trusted_client_ip = str(ip_address(forwarded))
                except ValueError:
                    pass
        if request.method in {"POST", "PUT", "DELETE", "PATCH"}:
            origin = request.headers.get("origin")
            if request.headers.get("x-quantengine-request") != "1" or (origin and origin not in origins):
                return JSONResponse({"detail": "Request origin or app header rejected"}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    @app.get("/health", tags=["system"])
    def health():
        with database.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "ok", "database": database.dialect.name, "paper": "synthetic"}

    app.include_router(auth.router)
    app.include_router(oauth.router)
    for protected in (research, market_workspace, live_dashboard, forecasts, workspace, paper):
        app.include_router(protected.router, dependencies=[Depends(auth.require_account)])
    return app


app = create_app()
