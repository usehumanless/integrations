"""The actions themselves. Each one is a plain async function registered with ``@tools.action('...')``, the
browser-use 1.0 way to give the agent a custom tool (browser_use/tools.py: ``Tools.action``)."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Annotated, Any, Literal, Optional
from urllib.parse import quote

import json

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
        'Returns an email address (channel "email"), a phone number that receives SMS (channel "sms", needs credits or an '
        'SMS plan) and/or a '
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

#: Saved logins (opt-in: ``register(tools, saved_logins=True)``). Same names and descriptions as the Humanless MCP
#: server's save_login / get_login (tests/mcp-saved-logins.json). Browser sessions are saved and restored by your code
#: around the run (``save_session`` / ``restore_session`` below), not by the model.
SAVED_LOGIN_ACTION_NAMES = ("save_login", "get_login")
SAVED_LOGIN_DESCRIPTIONS = {
    "save_login": (
        "Store the username/email and password an identity uses on a site (for your own apps, or apps you "
        "have permission to test), so you or another agent can sign in again later. Keyed by the site's "
        "origin; saving again updates it (omitted fields are kept). Pass generate_password: true (instead of "
        "password) BEFORE submitting a sign-up or change-password form to get a strong, site-safe password: "
        "it is stored and returned once, type it into the form. The password is encrypted at rest and only "
        "returned later by get_login to keys allowed to read secrets. Lives as long as the identity."
    ),
    "get_login": (
        "Return the username and password saved on an identity for a site (by save_login), to sign in again. "
        "Needs a key or connection allowed to read secrets. Every read is recorded in the account's audit "
        "log. Use get_session first when a session was saved: it avoids signing in at all."
    ),
}
P_LOGIN_IDENTITY_ID = "identity_id the login belongs to."
P_ORIGIN = 'The site\'s origin, e.g. "https://app.example.com" (a full URL is fine: only scheme + host are kept).'
P_USERNAME = "Username or email used on the site (usually the identity's email)."
P_PASSWORD = "The password you set on the site. Omit when using generate_password."
P_GENERATE = "Generate, store and return a new strong password (default false)."
P_PW_LENGTH = "With generate_password: length, default 24."
P_PW_SYMBOLS = "With generate_password: include symbols (default true; false for sites that refuse them)."
P_NOTES = "Optional non-secret notes (e.g. which sign-in method the site uses). Do not put secrets here."

#: Add to SYSTEM_HINT when saved logins are registered.
SAVED_LOGINS_HINT = (
    " Saved logins: when you sign up, call save_login with generate_password=true BEFORE submitting the form and type "
    "the password it returns; when a site asks you to sign in, call get_login for the saved username and password. "
    "If the browser was started with a saved session you may already be signed in: check before signing in."
)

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


async def create_sandbox_key(
    base_url: Optional[str] = None, *, utm_source: str = "humanless-browser-use", utm_medium: str = "package"
) -> dict[str, Any]:
    """POST /v1/sandbox/keys: a free 1-hour demo key (email/TOTP only; receives mail only from the Acme demo app).

    Tagged with utm_source/utm_medium so the key (and a later claim) is attributed to this package."""
    async with httpx.AsyncClient(timeout=30) as http:
        res = await http.post(
            f"{_base_url(base_url)}/v1/sandbox/keys",
            headers={"accept": "application/json"},
            json={"utm_source": utm_source, "utm_medium": utm_medium},
        )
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
        """Authenticator and saved-login routes (not in humanless==0.1.1's Python SDK yet)."""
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
        bad = [c for c in chans if c not in ("email", "sms", "totp")]
        if bad:
            return {"error": f"Unsupported channel(s) {bad}: use \"email\", \"sms\" and/or \"totp\"."}
        body: dict[str, Any] = {"channels": chans, "ttl_seconds": ttl_seconds or self.default_ttl_seconds}
        if declared_platforms:
            body["declared_platforms"] = list(declared_platforms)
        idn = await self._raw("POST", "/v1/identities", body)
        self.created.append(idn["identity_id"])
        out = {"identity_id": idn["identity_id"], "email": idn.get("email"), "expires_at": idn.get("expires_at")}
        if idn.get("phone"):
            out["phone"] = idn["phone"]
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
            # Same as the API/MCP server: the identity's own TOTP secret, or its only active imported authenticator.
            r = await self._raw("GET", f"{base}/totp")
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

    # ------------------------------------------------------------------ saved logins (actions) and sessions (host code)

    @staticmethod
    def _site(identity_id: str, kind: str, origin: str) -> str:
        return f"/v1/identities/{quote(identity_id, safe='')}/{kind}/{quote(origin.strip(), safe='')}"

    async def save_login(
        self,
        identity_id: str,
        origin: str,
        username: Optional[str] = None,
        password: Optional[str] = None,
        generate_password: bool = False,
        password_length: Optional[int] = None,
        password_symbols: Optional[bool] = None,
        notes: Optional[str] = None,
    ) -> dict[str, Any]:
        if generate_password and password:
            return {"error": "Pass either password or generate_password, not both."}
        path = self._site(identity_id, "logins", origin)
        try:
            if generate_password:
                body = {k: v for k, v in (("username", username), ("length", password_length), ("symbols", password_symbols)) if v is not None}
                r = await self._raw("POST", f"{path}/generate-password", body)
                if notes is not None:
                    await self._raw("PUT", path, {"notes": notes})
                return {"origin": r["origin"], "username": r.get("username"), "password": r["password"],
                        "next": "Type this password into the site's password field now."}
            body = {k: v for k, v in (("username", username), ("password", password), ("notes", notes)) if v is not None}
            if not body:
                return {"error": "Pass username and/or password (or generate_password=true)."}
            r = await self._raw("PUT", path, body)
            return {"origin": r["origin"], "username": r.get("username"), "has_password": r.get("has_password")}
        except HumanlessError as e:
            return {"error": f"{e.code}: {e}"}

    async def get_login(self, identity_id: str, origin: str) -> dict[str, Any]:
        try:
            r = await self._raw("GET", self._site(identity_id, "logins", origin))
        except HumanlessError as e:
            return {"error": f"{e.code}: {e}"}
        return {"origin": r["origin"], "username": r.get("username"), "password": r.get("password")}

    async def save_session(
        self, identity_id: str, origin: str, context: Any, *, expires_at: Optional[str] = None
    ) -> dict[str, Any]:
        """Save a Playwright (async API) BrowserContext's session, cookies + localStorage, after the agent signed in.
        Run it from your code after ``agent.run()``, not as an agent action."""
        body: dict[str, Any] = {"storage_state": await context.storage_state()}
        if expires_at is not None:
            body["expires_at"] = expires_at
        return await self._raw("PUT", self._site(identity_id, "sessions", origin), body)

    async def restore_session(self, identity_id: str, origin: str, context: Any) -> bool:
        """Load the saved session into a Playwright (async API) BrowserContext before the agent starts. False when
        none is saved or it expired (the agent then signs in, e.g. with get_login)."""
        try:
            r = await self._raw("GET", self._site(identity_id, "sessions", origin))
        except HumanlessError as e:
            if e.code in ("session_not_found", "session_expired"):
                return False
            raise
        state = r["storage_state"]
        if state.get("cookies"):
            await context.add_cookies(state["cookies"])
        origins = [o for o in state.get("origins", []) if o.get("localStorage")]
        if origins:
            await context.add_init_script(script=_RESTORE_SCRIPT % json.dumps(origins))
        return True

    # ------------------------------------------------------------------ browser-use wiring

    def register(self, tools: Tools, *, saved_logins: bool = False) -> Tools:
        """Register every action on a browser-use ``Tools`` and return it. The function name is the tool name the
        model sees; the description string is what it reads (both match the Humanless MCP server). ``saved_logins``
        adds save_login and get_login."""
        me = self

        if saved_logins:

            @tools.action(SAVED_LOGIN_DESCRIPTIONS["save_login"])
            async def save_login(
                identity_id: Annotated[str, Field(description=P_LOGIN_IDENTITY_ID)],
                origin: Annotated[str, Field(description=P_ORIGIN)],
                username: Annotated[Optional[str], Field(description=P_USERNAME)] = None,
                password: Annotated[Optional[str], Field(description=P_PASSWORD)] = None,
                generate_password: Annotated[Optional[bool], Field(description=P_GENERATE)] = None,
                password_length: Annotated[Optional[int], Field(description=P_PW_LENGTH, ge=12, le=64)] = None,
                password_symbols: Annotated[Optional[bool], Field(description=P_PW_SYMBOLS)] = None,
                notes: Annotated[Optional[str], Field(description=P_NOTES)] = None,
            ) -> dict:
                return await me.save_login(
                    identity_id, origin, username, password, bool(generate_password), password_length, password_symbols, notes
                )

            @tools.action(SAVED_LOGIN_DESCRIPTIONS["get_login"])
            async def get_login(
                identity_id: Annotated[str, Field(description=P_LOGIN_IDENTITY_ID)],
                origin: Annotated[str, Field(description=P_ORIGIN)],
            ) -> dict:
                return await me.get_login(identity_id, origin)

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


#: Restores saved localStorage once per browser context (a marker key keeps later page loads from overwriting it).
_RESTORE_SCRIPT = """
(() => {
  const saved = %s;
  const mine = saved.find((o) => o.origin === location.origin);
  if (!mine) return;
  try {
    if (localStorage.getItem("__humanless_session_restored")) return;
    for (const { name, value } of mine.localStorage || []) localStorage.setItem(name, value);
    localStorage.setItem("__humanless_session_restored", "1");
  } catch (e) {}
})();
"""


async def devtools_url(user_data_dir: str | Path, timeout: float = 10.0) -> str:
    """The CDP URL of a Chrome started with ``--remote-debugging-port=0`` (e.g. Playwright's
    ``launch_persistent_context(user_data_dir, args=["--remote-debugging-port=0"])``), for ``Browser(cdp_url=...)``.
    Chrome writes the port it picked to ``<user_data_dir>/DevToolsActivePort``."""
    f = Path(user_data_dir) / "DevToolsActivePort"
    deadline = asyncio.get_running_loop().time() + timeout
    while True:
        try:
            port = f.read_text().splitlines()[0].strip()
            if port.isdigit():
                return f"http://127.0.0.1:{port}"
        except (OSError, IndexError):
            pass
        if asyncio.get_running_loop().time() > deadline:
            raise TimeoutError(f"Chrome did not write {f} (was it started with --remote-debugging-port=0?)")
        await asyncio.sleep(0.05)
