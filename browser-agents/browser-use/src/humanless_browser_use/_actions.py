"""The actions themselves. Each one is a plain async function registered with ``@tools.action('...')``, the
browser-use 1.0 way to give the agent a custom tool (browser_use/tools.py: ``Tools.action``)."""

from __future__ import annotations

import os
from typing import Any, Optional
from urllib.parse import quote

import httpx
from browser_use import Tools
from humanless import AsyncHumanless, HumanlessError, HumanlessTimeoutError

DEFAULT_BASE_URL = "https://api.usehumanless.com"

ACTION_NAMES = (
    "create_inbox",
    "wait_for_email_code",
    "wait_for_magic_link",
    "enroll_authenticator",
    "get_authenticator_code",
    "delete_inbox",
)

#: Appended to the task so the model knows when to reach for the actions (pass to Agent(extend_system_message=...)).
SYSTEM_HINT = (
    "You have Humanless actions for sign-ups on apps the user owns or is authorized to test: "
    "create_inbox gives you a real email address; after submitting a form that sends a code, call "
    "wait_for_email_code (or wait_for_magic_link) with the identity_id instead of guessing. When a site shows a "
    "2FA QR code, read its otpauth:// URI or setup key from the page and call enroll_authenticator, then type the "
    "code it returns; later call get_authenticator_code. Never invent codes."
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
    """Holds the Humanless key and the inboxes this run created, so ``cleanup()`` can delete them."""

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

    async def create_inbox(self, ttl_seconds: Optional[int] = None) -> dict[str, Any]:
        async with self._client() as hl:
            idn = await hl.create_identity(["email"], ttl_seconds=ttl_seconds or self.default_ttl_seconds)
        self.created.append(idn["identity_id"])
        return {"identity_id": idn["identity_id"], "email": idn["email"], "expires_at": idn["expires_at"]}

    async def wait_for_email_code(self, identity_id: str, timeout_seconds: int = 90) -> dict[str, Any]:
        try:
            async with self._client() as hl:
                m = await hl.wait_for_code(identity_id, channel="email", timeout=timeout_seconds)
        except HumanlessTimeoutError:
            return {"error": f"No code arrived within {timeout_seconds}s. Check the form was submitted, then call again."}
        return {"code": m["code"], "sender": m["sender"], "subject": m["subject"]}

    async def wait_for_magic_link(self, identity_id: str, timeout_seconds: int = 90) -> dict[str, Any]:
        try:
            async with self._client() as hl:
                m = await hl.wait_for_link(identity_id, channel="email", timeout=timeout_seconds)
        except HumanlessTimeoutError:
            return {"error": f"No link arrived within {timeout_seconds}s. Check the form was submitted, then call again."}
        return {"url": m["url"], "sender": m["sender"], "subject": m["subject"]}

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

    async def get_authenticator_code(self, identity_id: str, authenticator_id: str) -> dict[str, Any]:
        r = await self._raw(
            "GET", f"/v1/identities/{quote(identity_id, safe='')}/authenticators/{quote(authenticator_id, safe='')}/code"
        )
        out = {"code": r["code"], "seconds_remaining": r["seconds_remaining"]}
        if r.get("next_code"):
            out["next_code"] = r["next_code"]  # use it if seconds_remaining is too short to type the code
        return out

    async def delete_inbox(self, identity_id: str) -> dict[str, Any]:
        async with self._client() as hl:
            r = await hl.delete_identity(identity_id)
        if identity_id in self.created:
            self.created.remove(identity_id)
        return dict(r)

    async def cleanup(self) -> None:
        """Delete every inbox this object created (idempotent; call it in ``finally``)."""
        for identity_id in list(self.created):
            try:
                await self.delete_inbox(identity_id)
            except HumanlessError:
                pass

    # ------------------------------------------------------------------ browser-use wiring

    def register(self, tools: Tools) -> Tools:
        """Register every action on a browser-use ``Tools`` and return it. The function name is the tool name the
        model sees; the description string is what it reads."""
        me = self

        @tools.action("Create a fresh Humanless email inbox for a sign-up on an app you are authorized to test. Returns identity_id and email.")
        async def create_inbox(ttl_seconds: Optional[int] = None) -> dict:
            return await me.create_inbox(ttl_seconds)

        @tools.action("Wait for the next email verification code (OTP) sent to a Humanless inbox. Call it right after submitting the form that sends the code.")
        async def wait_for_email_code(identity_id: str, timeout_seconds: int = 90) -> dict:
            return await me.wait_for_email_code(identity_id, timeout_seconds)

        @tools.action("Wait for the next magic sign-in / verification link emailed to a Humanless inbox. Returns url to open.")
        async def wait_for_magic_link(identity_id: str, timeout_seconds: int = 90) -> dict:
            return await me.wait_for_magic_link(identity_id, timeout_seconds)

        @tools.action("Import a site's 2FA authenticator (TOTP) into Humanless from the otpauth:// URI or the base32 setup key shown on the page. Returns authenticator_id and the current 6-digit code to type.")
        async def enroll_authenticator(identity_id: str, otpauth_uri: Optional[str] = None, secret: Optional[str] = None) -> dict:
            return await me.enroll_authenticator(identity_id, otpauth_uri, secret)

        @tools.action("Get the current 2FA code of an authenticator enrolled with enroll_authenticator.")
        async def get_authenticator_code(identity_id: str, authenticator_id: str) -> dict:
            return await me.get_authenticator_code(identity_id, authenticator_id)

        @tools.action("Delete a Humanless inbox (and its authenticators) when the flow is finished.")
        async def delete_inbox(identity_id: str) -> dict:
            return await me.delete_inbox(identity_id)

        return tools
