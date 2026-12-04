"""The actions themselves. Each one is a plain async function registered with ``@tools.action('...')``, the
browser-use 1.0 way to give the agent a custom tool (browser_use/tools.py: ``Tools.action``)."""

from __future__ import annotations

import os
from typing import Annotated, Any, Literal, Optional
from urllib.parse import quote

import httpx
from browser_use import Tools
from humanless import AsyncHumanless, HumanlessError, HumanlessTimeoutError
from pydantic import Field

DEFAULT_BASE_URL = "https://api.usehumanless.com"

ACTION_NAMES = (
    "create_verification_identity",
    "wait_for_verification_code",
    "enroll_authenticator",
    "get_authenticator_code",
    "delete_verification_identity",
)

# Names and descriptions are copied verbatim from the Humanless MCP server (tools/list at
# https://api.usehumanless.com/mcp), so an agent sees the same tools over MCP and in browser-use.
DESCRIPTIONS = {
    "create_verification_identity": (
        "Create a disposable identity for testing sign-up, login or 2FA on an app you own or are authorized to test. "
        'Returns an email address (channel "email"), (channel "sms" is not available yet: SMS is coming soon) and/or a '
        'TOTP secret to enroll as an authenticator app (channel "totp"). Each identity lives up to 24 hours '
        "(ttl_seconds). Use the returned identity_id with wait_for_verification_code. Delete it with "
        "delete_verification_identity when finished. If the identity will receive codes from a major consumer platform "
        "(Google, Apple, Microsoft, Meta, Amazon, ...) because it is the OWNER'S OWN account or test account there, pass "
        'declared_platforms (e.g. ["google"]); otherwise those codes can pause the identity pending an abuse review. '
        "Never declare accounts the owner is not entitled to use."
    ),
    "wait_for_verification_code": (
        "Block until the next email or SMS arrives for an identity, then return the extracted OTP code and/or magic "
        'link (shown as "OTP: <code>" / "Magic link: <url>"). Call it right after submitting the form that sends the '
        "code; do not sleep first. Each message is returned once. If nothing arrives before the timeout the result says "
        "so (not an error) and you can simply call again. Pass since_unix_ms (a time just before you triggered the "
        "message) to also catch a message that arrived before you started waiting."
    ),
    "enroll_authenticator": (
        'Save a TOTP authenticator (the 2FA "authenticator app" setup) for an identity, on an account you own or are '
        "authorized to test. Pass exactly one of: otpauth_uri (otpauth://totp/...), secret (the base32 setup key shown "
        "under \"can't scan the code?\", with optional issuer/label/digits/period/algorithm) or qr_image_base64 (a "
        "PNG/JPEG screenshot of the QR code, at most 2 MB). Returns authenticator_id and the current code to type into "
        "the site's confirmation field. The secret is stored encrypted and is never shown again: later codes come from "
        "get_authenticator_code. If the site then shows backup/recovery codes, save them with store_backup_codes."
    ),
    "get_authenticator_code": (
        "Return the current code of an imported authenticator (pick it by authenticator_id, or by issuer when only one "
        "matches) and how many seconds it stays valid. Near the end of a period next_code is included too."
    ),
    "delete_verification_identity": (
        "Delete an identity when you are done with it (frees a slot under the plan's active-identity limit). Its email "
        "address stops receiving mail. Safe to call more than once."
    ),
}

#: MCP parameter descriptions (same source).
P_IDENTITY_ID = "identity_id returned by create_verification_identity."
P_IDENTITY_ID_AUTH = "identity_id the authenticator belongs to."
P_CHANNELS = 'Which channels to provision. Default ["email"].'
P_TTL = "How long the identity lives before it expires. Defaults to the server default."
P_DECLARED = (
    "Consumer platforms (watch-list ids such as google, apple, microsoft, meta, amazon) on which this identity is the "
    "account owner's OWN account or test account. Only with an account-wide key. Omit for your own apps."
)
P_WAIT_CHANNEL = 'Only wait for this channel. Default "any".'
P_TIMEOUT = "Seconds to wait (default 30, max 60)."
P_SINCE = "Only return messages received at or after this Unix time in milliseconds."
P_OTPAUTH = "otpauth://totp/Issuer:account?secret=...&issuer=..."
P_SECRET = "Base32 setup key (spaces and lower case are fine)."
P_AUTH_ID = "From enroll_authenticator or list_authenticators."
P_ISSUER_ALT = 'Alternative to authenticator_id, e.g. "GitHub".'

WAIT_DEFAULT_TIMEOUT_S = 30
WAIT_MAX_TIMEOUT_S = 60

#: Appended to the task so the model knows when to reach for the actions (pass to Agent(extend_system_message=...)).
SYSTEM_HINT = (
    "You have Humanless actions for sign-up, login and 2FA on apps the user owns or is authorized to test. Flow: "
    "create_verification_identity -> fill the form with its email -> wait_for_verification_code with the identity_id "
    "(returns the OTP code and/or magic link; never guess codes) -> when a site shows a 2FA QR code, read its "
    "otpauth:// URI or setup key from the page and call enroll_authenticator, then type the code it returns; later "
    "call get_authenticator_code -> delete_verification_identity when done."
)


def _base_url(base_url: Optional[str]) -> str:
    url = base_url or os.environ.get("HUMANLESS_BASE_URL") or DEFAULT_BASE_URL
    url = url.rstrip("/")
    return url[:-3] if url.lower().endswith("/v1") else url


async def create_sandbox_key(base_url: Optional[str] = None) -> dict[str, Any]:
    """POST /v1/sandbox/keys: a free 1-hour demo key (email/TOTP only; receives mail only from the Acme demo app)."""
    async with httpx.AsyncClient(timeout=30) as http:
        res = await http.post(f"{_base_url(base_url)}/v1/sandbox/keys", headers={"accept": "application/json"})
    if res.status_code >= 400:
        try:
            err = res.json().get("error", {})
        except ValueError:
            err = {}
        raise HumanlessError(res.status_code, err.get("code", f"http_{res.status_code}"), err.get("message", res.text[:200]))
    return res.json()


class HumanlessActions:
    """Holds the Humanless key and the identities this run created, so ``cleanup()`` can delete them."""

    def __init__(self, api_key: Optional[str] = None, *, base_url: Optional[str] = None, default_ttl_seconds: int = 3600):
        key = api_key or os.environ.get("HUMANLESS_API_KEY")
        if not key:
            raise ValueError("HumanlessActions: pass api_key=... or set HUMANLESS_API_KEY")
        self._api_key = key
        self.base_url = _base_url(base_url)
        self.default_ttl_seconds = default_ttl_seconds
        self.created: list[str] = []

    # A fresh client per call: browser-use may run actions on a different event loop than the one this object was
    # built on (Agent.run_sync), and an httpx.AsyncClient must not cross loops.
    def _client(self) -> AsyncHumanless:
        return AsyncHumanless(self._api_key, base_url=self.base_url)

    async def _raw(self, method: str, path: str, body: Any = None) -> Any:
        """Authenticator routes (not in humanless==0.1.1's Python SDK yet)."""
        async with httpx.AsyncClient(timeout=30) as http:
            res = await http.request(
                method,
                f"{self.base_url}{path}",
                headers={"authorization": f"Bearer {self._api_key}", "accept": "application/json"},
                json=body,
            )
        data = res.json() if res.content else None
        if res.status_code >= 400:
            err = (data or {}).get("error", {}) if isinstance(data, dict) else {}
            raise HumanlessError(res.status_code, err.get("code", f"http_{res.status_code}"), err.get("message", res.text[:200]))
        return data


    # ------------------------------------------------------------------ actions (plain functions the model calls)

    async def create_verification_identity(
        self,
        channels: Optional[list[str]] = None,
        ttl_seconds: Optional[int] = None,
        declared_platforms: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        chans = list(channels or ["email"])
        bad = [c for c in chans if c not in ("email", "totp")]
        if bad:
            return {"error": f"Unsupported channel(s) {bad}: use \"email\" and/or \"totp\" (SMS is coming soon)."}
        body: dict[str, Any] = {"channels": chans, "ttl_seconds": ttl_seconds or self.default_ttl_seconds}
        if declared_platforms:
            body["declared_platforms"] = list(declared_platforms)
        idn = await self._raw("POST", "/v1/identities", body)
        self.created.append(idn["identity_id"])
        out = {"identity_id": idn["identity_id"], "email": idn.get("email"), "expires_at": idn.get("expires_at")}
        if idn.get("totp_secret"):
            out["totp_secret"] = idn["totp_secret"]
        return out

    async def wait_for_verification_code(
        self,
        identity_id: str,
        channel: str = "any",
        timeout_seconds: float = WAIT_DEFAULT_TIMEOUT_S,
        since_unix_ms: Optional[int] = None,
    ) -> dict[str, Any]:
        timeout = min(max(float(timeout_seconds), 0.0), float(WAIT_MAX_TIMEOUT_S))
        try:
            async with self._client() as hl:
                m = await hl.wait_for_message(identity_id, channel=channel, timeout=timeout, since=since_unix_ms)  # type: ignore[arg-type]
        except HumanlessTimeoutError:
            return {
                "status": "timeout",
                "identity_id": identity_id,
                "message": f"No message arrived within {timeout:g} seconds. Nothing is wrong yet: make sure the form "
                "was submitted, then call wait_for_verification_code again with the same identity_id.",
            }
        out: dict[str, Any] = {"status": "received", "identity_id": identity_id}
        if m.get("code"):
            out["code"] = m["code"]
        if m.get("url"):
            out["url"] = m["url"]
        out.update({"sender": m.get("sender"), "subject": m.get("subject"), "received_at": m.get("received_at")})
        if not m.get("code") and not m.get("url"):
            out["snippet"] = m.get("raw_snippet")
        return out

    async def enroll_authenticator(
        self, identity_id: str, otpauth_uri: Optional[str] = None, secret: Optional[str] = None
    ) -> dict[str, Any]:
        if bool(otpauth_uri) == bool(secret):
            return {"error": "Pass exactly one of otpauth_uri (otpauth://totp/...) or secret (the base32 setup key)."}
        body = {"otpauth_uri": otpauth_uri} if otpauth_uri else {"secret": secret}
        r = await self._raw("POST", f"/v1/identities/{quote(identity_id, safe='')}/authenticators", body)
        return {
            "authenticator_id": r["authenticator_id"],
            "code": r["current_code"],
            "seconds_remaining": r["seconds_remaining"],
            "warning": r.get("warning"),
        }

    async def get_authenticator_code(
        self, identity_id: str, authenticator_id: Optional[str] = None, issuer: Optional[str] = None
    ) -> dict[str, Any]:
        base = f"/v1/identities/{quote(identity_id, safe='')}"
        if authenticator_id:
            r = await self._raw("GET", f"{base}/authenticators/{quote(authenticator_id, safe='')}/code")
        elif issuer:
            r = await self._raw("GET", f"{base}/totp?issuer={quote(issuer, safe='')}")
        else:
            return {"error": "Pass authenticator_id (from enroll_authenticator) or issuer."}
        out = {"code": r["code"], "seconds_remaining": r["seconds_remaining"]}
        if r.get("next_code"):
            out["next_code"] = r["next_code"]  # use it if seconds_remaining is too short to type the code
        return out

    async def delete_verification_identity(self, identity_id: str) -> dict[str, Any]:
        async with self._client() as hl:
            r = await hl.delete_identity(identity_id)
        if identity_id in self.created:
            self.created.remove(identity_id)
        return dict(r)

    async def cleanup(self) -> None:
        """Delete every identity this object created (idempotent; call it in ``finally``)."""
        for identity_id in list(self.created):
            try:
                await self.delete_verification_identity(identity_id)
            except HumanlessError:
                pass

    # ------------------------------------------------------------------ browser-use wiring

    def register(self, tools: Tools) -> Tools:
        """Register every action on a browser-use ``Tools`` and return it. The function name is the tool name the
        model sees; the description string is what it reads (both match the Humanless MCP server)."""
        me = self

        @tools.action(DESCRIPTIONS["create_verification_identity"])
        async def create_verification_identity(
            channels: Annotated[Optional[list[Literal["email", "totp"]]], Field(description=P_CHANNELS)] = None,
            ttl_seconds: Annotated[Optional[int], Field(description=P_TTL)] = None,
            declared_platforms: Annotated[Optional[list[str]], Field(description=P_DECLARED)] = None,
        ) -> dict:
            return await me.create_verification_identity(
                list(channels) if channels else None, ttl_seconds, declared_platforms
            )

        @tools.action(DESCRIPTIONS["wait_for_verification_code"])
        async def wait_for_verification_code(
            identity_id: Annotated[str, Field(description=P_IDENTITY_ID)],
            channel: Annotated[Literal["any", "email"], Field(description=P_WAIT_CHANNEL)] = "any",
            timeout_seconds: Annotated[float, Field(description=P_TIMEOUT, ge=0, le=WAIT_MAX_TIMEOUT_S)] = WAIT_DEFAULT_TIMEOUT_S,
            since_unix_ms: Annotated[Optional[int], Field(description=P_SINCE, ge=0)] = None,
        ) -> dict:
            return await me.wait_for_verification_code(identity_id, channel, timeout_seconds, since_unix_ms)

        @tools.action(DESCRIPTIONS["enroll_authenticator"])
        async def enroll_authenticator(
            identity_id: Annotated[str, Field(description=P_IDENTITY_ID_AUTH)],
            otpauth_uri: Annotated[Optional[str], Field(description=P_OTPAUTH)] = None,
            secret: Annotated[Optional[str], Field(description=P_SECRET)] = None,
        ) -> dict:
            return await me.enroll_authenticator(identity_id, otpauth_uri, secret)

        @tools.action(DESCRIPTIONS["get_authenticator_code"])
        async def get_authenticator_code(
            identity_id: Annotated[str, Field(description=P_IDENTITY_ID_AUTH)],
            authenticator_id: Annotated[Optional[str], Field(description=P_AUTH_ID)] = None,
            issuer: Annotated[Optional[str], Field(description=P_ISSUER_ALT)] = None,
        ) -> dict:
            return await me.get_authenticator_code(identity_id, authenticator_id, issuer)

        @tools.action(DESCRIPTIONS["delete_verification_identity"])
        async def delete_verification_identity(identity_id: Annotated[str, Field(description=P_IDENTITY_ID)]) -> dict:
            return await me.delete_verification_identity(identity_id)

        return tools
