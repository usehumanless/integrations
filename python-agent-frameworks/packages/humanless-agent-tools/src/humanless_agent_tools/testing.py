"""An in-memory fake of the Humanless REST API on ``httpx.MockTransport``, for unit tests of agents that use the
Humanless tools (no network, no API key).

    from humanless_agent_tools.testing import FakeHumanlessAPI

    api = FakeHumanlessAPI()
    client = api.agent_client()
    idn = client.create_identity(["email"])
    api.deliver(idn["identity_id"], code="123456")
"""

from __future__ import annotations

import html
import json
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, unquote

import httpx
from humanless import Humanless

from ._client import HumanlessAgentClient


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(d: datetime) -> str:
    return d.isoformat().replace("+00:00", "Z")


def _err(status: int, code: str, message: str) -> httpx.Response:
    return httpx.Response(status, json={"error": {"code": code, "message": message}})


class FakeHumanlessAPI:
    """Implements the endpoints the tools call. ``requests`` records ``(method, path, json_body)``."""

    def __init__(self, base_url: str = "https://api.test") -> None:
        self.base_url = base_url
        self.identities: Dict[str, Dict[str, Any]] = {}
        self.inbox: Dict[str, List[Dict[str, Any]]] = {}
        self.authenticators: Dict[str, Dict[str, Any]] = {}
        self.backup_codes: Dict[str, List[str]] = {}
        self.requests: List[Tuple[str, str, Any]] = []

    # ---- test helpers --------------------------------------------------------------------------------------
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self._handle)

    def sdk_client(self, api_key: str = "hl_test_key") -> Humanless:
        return Humanless(api_key, base_url=self.base_url, http_client=httpx.Client(transport=self.transport()))

    def agent_client(self, api_key: str = "hl_test_key") -> HumanlessAgentClient:
        return HumanlessAgentClient(client=self.sdk_client(api_key))

    def deliver(
        self,
        identity_id: str,
        *,
        code: Optional[str] = None,
        url: Optional[str] = None,
        subject: str = "Your code",
        sender: str = "no-reply@app.test",
    ) -> Dict[str, Any]:
        msg = {
            "type": "otp" if code else ("magic_link" if url else "raw"),
            "code": code,
            "url": url,
            "channel": "email",
            "sender": sender,
            "subject": subject,
            "received_at": _iso(_now()),
            "raw_snippet": f"Your code is {code}" if code else (url or "hello"),
        }
        self.inbox.setdefault(identity_id, []).append(msg)
        return msg

    # ---- routing -------------------------------------------------------------------------------------------
    def _handle(self, req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content) if req.content else None
        path = req.url.path
        query = {k: v[0] for k, v in parse_qs(req.url.query.decode() if isinstance(req.url.query, bytes) else req.url.query).items()}
        self.requests.append((req.method, path, body))
        if not req.headers.get("authorization", "").startswith("Bearer "):
            return _err(401, "unauthorized", "Missing API key")
        m, p = req.method, [unquote(s) for s in path.strip("/").split("/")]
        if p[:2] != ["v1", "identities"]:
            return _err(404, "route_not_found", "Not found")
        rest = p[2:]
        if not rest:
            if m == "POST":
                return self._create(body or {})
            if m == "GET":
                return self._list(query)
        iid = rest[0]
        idn = self.identities.get(iid)
        if idn is None or (idn["status"] != "active" and not (m == "DELETE" and len(rest) == 1)):
            return _err(404, "identity_not_found", f"No active identity {iid}")
        if len(rest) == 1:
            if m == "GET":
                return httpx.Response(200, json=idn)
            if m == "DELETE":
                idn["status"] = "deleted"
                return httpx.Response(200, json={"identity_id": iid, "status": "deleted"})
        sub = rest[1]
        if sub == "wait" and m == "GET":
            box = self.inbox.get(iid, [])
            since = int(query["since"]) if "since" in query else None
            for i, msg in enumerate(box):
                ts = datetime.fromisoformat(msg["received_at"].replace("Z", "+00:00")).timestamp() * 1000
                if since is None or ts >= since:
                    return httpx.Response(200, json=box.pop(i))
            return _err(408, "timeout", "No message")
        if sub == "totp" and m == "GET":
            if "authenticator_id" in query or "issuer" in query:
                a = self._pick(iid, query.get("authenticator_id"), query.get("issuer"))
                if isinstance(a, httpx.Response):
                    return a
                return httpx.Response(200, json=self._code(a))
            if "totp" not in idn["channels"]:
                return _err(409, "totp_not_enabled", "Identity has no TOTP channel")
            return httpx.Response(200, json={"code": "111111", "seconds_remaining": 20})
        if sub == "authenticators":
            return self._authenticators(m, iid, idn, rest[2:], body or {})
        return _err(404, "route_not_found", "Not found")

    def _create(self, body: Dict[str, Any]) -> httpx.Response:
        channels = body.get("channels") or ["email"]
        if "sms" in channels:
            return _err(403, "sms_unavailable", "SMS is coming soon")
        iid = str(uuid.uuid4())
        now = _now()
        idn = {
            "identity_id": iid,
            "channels": channels,
            "email": f"{iid[:8]}@inbox.test" if "email" in channels else None,
            "phone": None,
            "totp_secret": "JBSWY3DPEHPK3PXP" if "totp" in channels else None,
            "status": "active",
            "expires_at": _iso(now + timedelta(seconds=body.get("ttl_seconds") or 3600)),
            "created_at": _iso(now),
            "ended_at": None,
        }
        if body.get("declared_platforms"):
            idn["declared_platforms"] = list(body["declared_platforms"])
        self.identities[iid] = idn
        return httpx.Response(201, json=idn)

    def _list(self, q: Dict[str, str]) -> httpx.Response:
        items = [i for i in self.identities.values() if q.get("status") == "all" or i["status"] == "active"]
        items.reverse()
        limit = int(q.get("limit", 50))
        return httpx.Response(200, json={"identities": items[:limit], "next_cursor": "c2" if len(items) > limit else None})

    def _pick(self, iid: str, aid: Optional[str], issuer: Optional[str]) -> Any:
        live = [a for a in self.authenticators.values() if a["identity_id"] == iid and a["revoked_at"] is None]
        if aid is not None:
            live = [a for a in live if a["authenticator_id"] == aid]
        if issuer is not None:
            live = [a for a in live if (a["issuer"] or "").lower() == issuer.lower()]
        if not live:
            return _err(404, "authenticator_not_found", "No such authenticator")
        if len(live) > 1:
            return _err(409, "authenticator_ambiguous", "More than one authenticator matches")
        return live[0]

    @staticmethod
    def _code(a: Dict[str, Any]) -> Dict[str, Any]:
        return {"authenticator_id": a["authenticator_id"], "issuer": a["issuer"], "code": "654321", "seconds_remaining": 25}

    def _authenticators(self, m: str, iid: str, idn: Dict[str, Any], rest: List[str], body: Dict[str, Any]) -> httpx.Response:
        if not rest:
            if m == "POST":
                sources = [k for k in ("otpauth_uri", "secret", "qr_image") if body.get(k)]
                if len(sources) != 1:
                    return _err(400, "invalid_request", "Pass exactly one of otpauth_uri, secret or qr_image")
                issuer, label = body.get("issuer"), body.get("label")
                if body.get("otpauth_uri"):
                    mm = re.match(r"otpauth://totp/([^:?]+)(?::([^?]+))?", unquote(body["otpauth_uri"]))
                    if not mm:
                        return _err(400, "invalid_otpauth_uri", "Not an otpauth://totp URI")
                    issuer = issuer or mm.group(1)
                    label = label or mm.group(2)
                aid = str(uuid.uuid4())
                a = {
                    "authenticator_id": aid,
                    "identity_id": iid,
                    "issuer": issuer,
                    "label": label,
                    "algorithm": (body.get("algorithm") or "SHA1").upper(),
                    "digits": body.get("digits") or 6,
                    "period": body.get("period") or 30,
                    "backup_codes_remaining": 0,
                    "created_at": _iso(_now()),
                    "last_used_at": None,
                    "revoked_at": None,
                }
                self.authenticators[aid] = a
                out = {k: a[k] for k in ("authenticator_id", "identity_id", "issuer", "label", "algorithm", "digits", "period")}
                out.update(
                    identity_expires_at=idn["expires_at"],
                    warning="This authenticator ends with its identity.",
                    current_code="654321",
                    seconds_remaining=25,
                )
                return httpx.Response(201, json=out)
            if m == "GET":
                items = [a for a in self.authenticators.values() if a["identity_id"] == iid and a["revoked_at"] is None]
                return httpx.Response(200, json={"authenticators": items})
        a = self.authenticators.get(rest[0])
        if a is None or a["identity_id"] != iid:
            return _err(404, "authenticator_not_found", "No such authenticator")
        aid = a["authenticator_id"]
        if len(rest) == 1 and m == "DELETE":
            a["revoked_at"] = a["revoked_at"] or _iso(_now())
            self.backup_codes.pop(aid, None)
            return httpx.Response(200, json={"authenticator_id": aid, "status": "revoked"})
        if a["revoked_at"] is not None:
            return _err(404, "authenticator_not_found", "Authenticator is revoked")
        if rest[1:] == ["code"] and m == "GET":
            return httpx.Response(200, json=self._code(a))
        if rest[1:] == ["backup_codes"]:
            if m == "POST":
                self.backup_codes[aid] = list(body["codes"])
                a["backup_codes_remaining"] = len(body["codes"])
                return httpx.Response(200, json={"authenticator_id": aid, "stored": len(body["codes"]), "remaining": len(body["codes"])})
            if m == "GET":
                n = len(self.backup_codes.get(aid, []))
                return httpx.Response(200, json={"authenticator_id": aid, "total": n, "remaining": n})
        if rest[1:] == ["backup_codes", "use"] and m == "POST":
            codes = self.backup_codes.get(aid, [])
            if not codes:
                return _err(409, "backup_codes_exhausted", "No unused backup codes left")
            code = codes.pop(0)
            a["backup_codes_remaining"] = len(codes)
            return httpx.Response(200, json={"authenticator_id": aid, "code": code, "remaining": len(codes)})
        return _err(404, "route_not_found", "Not found")


class DemoAcme:
    """Drives the Humanless demo app (``/demo/acme``), the only sender a sandbox identity receives mail from.
    For live end-to-end tests with a free sandbox key; the demo app exists for exactly this."""

    def __init__(self, base_url: str = "https://api.usehumanless.com", http_client: Optional[httpx.Client] = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.http = http_client or httpx.Client(timeout=30, follow_redirects=True)

    def _post(self, path: str, data: Dict[str, str]) -> str:
        res = self.http.post(f"{self.base_url}/demo/acme/{path}", data=data)
        res.raise_for_status()
        return res.text

    def signup(self, email: str) -> str:
        """Makes the demo app email a 6-digit code to ``email`` (a sandbox identity's address)."""
        return self._post("signup", {"email": email})

    def verify(self, email: str, code: str) -> str:
        """Submits the email code; returns the otpauth:// URI of the 2FA setup page the app shows next."""
        page = self._post("verify", {"email": email, "code": code})
        m = re.search(r'id="otpauth-uri">([^<]+)<', page)
        if not m:
            raise AssertionError("demo app did not show the 2FA setup page (wrong code?)")
        return html.unescape(m.group(1))

    def enable_2fa(self, email: str, code: str) -> bool:
        """Submits the authenticator code; True when the demo app accepted it."""
        return "two-factor authentication turned on" in self._post("2fa", {"email": email, "code": code})


def sandbox_key_for_tests(cache_path: Optional[str] = None) -> str:
    """A sandbox key for live tests, minting as few as possible (the API allows 5 mints per hour per address and
    5 identities per key): ``HUMANLESS_SANDBOX_KEY`` if set, else a cached key with identities to spare, else a
    new one. Each call counts as one identity against the cached key."""
    import os
    import tempfile
    import time

    from ._client import mint_sandbox_key

    env = os.environ.get("HUMANLESS_SANDBOX_KEY")
    if env:
        return env
    path = cache_path or os.path.join(tempfile.gettempdir(), "humanless-agent-tools-sandbox-key.json")
    try:
        with open(path) as f:
            cached = json.load(f)
    except (OSError, ValueError):
        cached = {}
    ok = cached.get("used", 99) < 5 and cached.get("expires", 0) - time.time() > 300
    if not ok:
        minted = mint_sandbox_key()
        exp = datetime.fromisoformat(minted["expires_at"].replace("Z", "+00:00")).timestamp()
        cached = {"key": minted["key"], "expires": exp, "used": 0}
    cached["used"] += 1
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(cached, f)
    return str(cached["key"])
