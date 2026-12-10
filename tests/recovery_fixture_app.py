"""Isolated browser-test server. Never imported or packaged by the runtime."""

import json
import os
from uuid import uuid4

import httpx
from quantengine import mail
from quantengine.main import create_app

outbox = os.environ["QE_TEST_OUTBOX"]
expected_auth = "Bearer re_browser_fixture"
if os.environ.get("QUANTENGINE_RESEND_API_KEY") != "re_browser_fixture":
    raise RuntimeError("Browser mail fixtures must use the test-only key")


def capture(request):
    if str(request.url) != mail.RESEND_EMAILS or request.headers.get("Authorization") != expected_auth:
        return httpx.Response(400)
    message = json.loads(request.content)
    line = json.dumps({k: message[k] for k in ("to", "subject", "text")}).encode() + b"\n"
    descriptor = os.open(outbox, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "wb") as file:
        file.write(line)
    return httpx.Response(200, json={"id": uuid4().hex})


def fixture_http_client():
    return httpx.Client(transport=httpx.MockTransport(capture))


mail.http_client = fixture_http_client
app = create_app()
