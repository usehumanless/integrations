"""Skyvern ``totp_url`` (TOTP / 2FA webhook) bridge backed by Humanless.

Skyvern's contract (skyvern/services/otp_service.py, ``_get_otp_value_from_url``, skyvern 1.0.58):

* While a task or workflow is waiting for a 2FA / verification code, Skyvern POSTs to the ``totp_url`` you gave it
  (``totp_verification_url`` on the API) about every 10 s, for up to 15 min, with a 30 s request timeout.
* Body (JSON, compact separators): any of ``{"task_id": ..., "workflow_run_id": ..., "workflow_permanent_id": ...}``.
  The body does NOT carry ``totp_identifier``, so this bridge puts the Humanless ids in the URL path.
* Headers: ``x-skyvern-timestamp`` (unix seconds) and ``x-skyvern-signature`` = hex HMAC-SHA256 of the raw body,
  keyed with your Skyvern API key (skyvern/forge/sdk/core/security.py, ``generate_skyvern_webhook_signature``).
* Expected answer: HTTP 200, JSON object ``{"verification_code": "123456"}``. A 200 with no / empty
  ``verification_code`` means "not yet": Skyvern polls again. A string longer than 10 chars (e.g. a magic link) is
  parsed by Skyvern's LLM step into a code or link.

Routes:

* ``POST /skyvern/totp/email/{identity_id}`` - waits (up to BRIDGE_WAIT_SECONDS, default 20) for the next code
  emailed to that Humanless inbox. ``?kind=link`` waits for a magic link instead, ``?kind=any`` for either.
* ``POST /skyvern/totp/authenticator/{identity_id}/{authenticator_id}`` - the current code of an authenticator
  imported into Humanless (waits out the last 3 s of a period so the code is still valid when typed).
* ``GET /healthz``.

Use Humanless only for apps and accounts you own or are authorized to use or test.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Callable, Optional
from urllib.parse import quote

import httpx
from humanless import AsyncHumanless, HumanlessError, HumanlessTimeoutError
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

log = logging.getLogger("humanless_skyvern_bridge")

# Skyvern's request timeout is 30 s (DEFAULT_REQUEST_TIMEOUT); answer well before it.
DEFAULT_WAIT_SECONDS = 20.0
MAX_WAIT_SECONDS = 25.0
SIGNATURE_MAX_AGE_SECONDS = 300


@dataclass
class BridgeConfig:
    humanless_api_key: str
    #: Your Skyvern API key: verifies x-skyvern-signature. None only with allow_unsigned=True (local testing).
    skyvern_api_key: Optional[str]
    humanless_base_url: Optional[str] = None
    wait_seconds: float = DEFAULT_WAIT_SECONDS
    allow_unsigned: bool = False
    #: If set, only these Humanless identity ids can be read through the bridge.
    allowed_identity_ids: Optional[set[str]] = None
    #: For tests: an httpx transport used for Humanless calls.
    transport: Optional[httpx.AsyncBaseTransport] = None
    clock: Callable[[], float] = field(default=time.time)

    @classmethod
    def from_env(cls) -> "BridgeConfig":
        key = os.environ.get("HUMANLESS_API_KEY")
        if not key:
            raise SystemExit("Set HUMANLESS_API_KEY (ideally an identity-scoped key with read + totp permissions)")
        allow_unsigned = os.environ.get("BRIDGE_ALLOW_UNSIGNED") == "1"
        sk = os.environ.get("SKYVERN_API_KEY")
        if not sk and not allow_unsigned:
            raise SystemExit("Set SKYVERN_API_KEY to verify Skyvern's signature (or BRIDGE_ALLOW_UNSIGNED=1 for local tests only)")
        ids = os.environ.get("BRIDGE_ALLOWED_IDENTITY_IDS")
        return cls(
            humanless_api_key=key,
            skyvern_api_key=sk,
            humanless_base_url=os.environ.get("HUMANLESS_BASE_URL"),
            wait_seconds=min(float(os.environ.get("BRIDGE_WAIT_SECONDS", DEFAULT_WAIT_SECONDS)), MAX_WAIT_SECONDS),
            allow_unsigned=allow_unsigned,
            allowed_identity_ids={i.strip() for i in ids.split(",") if i.strip()} if ids else None,
        )


def skyvern_signature(body: bytes, api_key: str) -> str:
    """What Skyvern sends in x-skyvern-signature: hex HMAC-SHA256 of the raw request body, keyed with the API key."""
    return hmac.new(api_key.encode("utf-8"), msg=body, digestmod=hashlib.sha256).hexdigest()


def _verify(request_headers: Any, body: bytes, cfg: BridgeConfig) -> Optional[str]:
    """None when the request is authentic, else the reason it is not."""
    if cfg.skyvern_api_key is None:
        return None if cfg.allow_unsigned else "bridge has no SKYVERN_API_KEY"
    sig = request_headers.get("x-skyvern-signature")
    ts = request_headers.get("x-skyvern-timestamp")
    if not sig or not ts:
        return "missing x-skyvern-signature / x-skyvern-timestamp"
    try:
        age = abs(cfg.clock() - int(ts))
    except ValueError:
        return "bad x-skyvern-timestamp"
    if age > SIGNATURE_MAX_AGE_SECONDS:
        return "stale x-skyvern-timestamp"
    if not hmac.compare_digest(sig, skyvern_signature(body, cfg.skyvern_api_key)):
        return "bad x-skyvern-signature"
    return None


def _no_code_yet(reason: str) -> JSONResponse:
    # 200 + JSON object without a code: Skyvern logs it and polls again in ~10 s (no failure counted).
    return JSONResponse({"verification_code": None, "status": "pending", "detail": reason})


def create_app(cfg: Optional[BridgeConfig] = None) -> Starlette:
    cfg = cfg or BridgeConfig.from_env()

    @asynccontextmanager
    async def client() -> AsyncIterator[AsyncHumanless]:
        async with httpx.AsyncClient(transport=cfg.transport) as http:
            yield AsyncHumanless(cfg.humanless_api_key, base_url=cfg.humanless_base_url, http_client=http)

    async def authenticate(request: Request) -> tuple[Optional[JSONResponse], dict]:
        body = await request.body()
        reason = _verify(request.headers, body, cfg)
        if reason:
            log.warning("rejected Skyvern callback: %s", reason)
            return JSONResponse({"error": reason}, status_code=401), {}
        try:
            payload = json.loads(body) if body else {}
        except ValueError:
            payload = {}
        identity_id = request.path_params["identity_id"]
        if cfg.allowed_identity_ids is not None and identity_id not in cfg.allowed_identity_ids:
            return JSONResponse({"error": "identity not allowed"}, status_code=403), {}
        return None, payload if isinstance(payload, dict) else {}

    async def email_code(request: Request) -> JSONResponse:
        denied, payload = await authenticate(request)
        if denied:
            return denied
        identity_id = request.path_params["identity_id"]
        kind = request.query_params.get("kind", "code")
        if kind not in ("code", "link", "any"):
            return JSONResponse({"error": "kind must be code, link or any"}, status_code=400)
        run = payload.get("workflow_run_id") or payload.get("task_id")
        try:
            async with client() as hl:
                if kind == "code":
                    m = await hl.wait_for_code(identity_id, channel="email", timeout=cfg.wait_seconds)
                elif kind == "link":
                    m = await hl.wait_for_link(identity_id, channel="email", timeout=cfg.wait_seconds)
                else:
                    m = await hl.wait_for_message(identity_id, channel="email", timeout=cfg.wait_seconds)
        except HumanlessTimeoutError:
            return _no_code_yet("no new message yet")
        except HumanlessError as e:
            log.warning("humanless error for run %s: %s", run, e.code)
            # 200 keeps Skyvern polling (an expired/unknown inbox will just time out the task with a clear log).
            return _no_code_yet(f"humanless: {e.code}")
        value = m.get("code") if kind != "link" and m.get("code") else m.get("url")
        if not value:
            return _no_code_yet("message had no code or link")
        log.info("served %s to Skyvern run %s", "code" if value == m.get("code") else "link", run)
        return JSONResponse({"verification_code": value})

    async def authenticator_code(request: Request) -> JSONResponse:
        denied, payload = await authenticate(request)
        if denied:
            return denied
        identity_id = request.path_params["identity_id"]
        authenticator_id = request.path_params["authenticator_id"]
        path = f"/v1/identities/{quote(identity_id, safe='')}/authenticators/{quote(authenticator_id, safe='')}/code"
        try:
            async with client() as hl:
                # humanless==0.1.1's Python SDK has no authenticator helpers yet: same auth/error handling via _request
                r = await hl._request("GET", path)
                if r["seconds_remaining"] <= 3:  # would expire while Skyvern types it: wait for the next period
                    await asyncio.sleep(r["seconds_remaining"] + 0.5)
                    r = await hl._request("GET", path)
        except HumanlessError as e:
            log.warning("humanless error for run %s: %s", payload.get("workflow_run_id") or payload.get("task_id"), e.code)
            return _no_code_yet(f"humanless: {e.code}")
        return JSONResponse({"verification_code": r["code"]})

    async def healthz(_: Request) -> JSONResponse:
        return JSONResponse({"ok": True})

    return Starlette(
        routes=[
            Route("/skyvern/totp/email/{identity_id}", email_code, methods=["POST"]),
            Route("/skyvern/totp/authenticator/{identity_id}/{authenticator_id}", authenticator_code, methods=["POST"]),
            Route("/healthz", healthz, methods=["GET"]),
        ]
    )
