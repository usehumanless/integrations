"""A thin layer over the ``humanless`` Python SDK that adds the endpoints the SDK does not wrap yet
(imported authenticators, backup codes, sandbox keys). Everything else goes through the SDK unchanged."""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional, Sequence
from urllib.parse import quote, urlencode

import httpx
from humanless import Humanless, HumanlessError

DEFAULT_BASE_URL = "https://api.usehumanless.com"


def _seg(value: str) -> str:
    return quote(value, safe="-_.!~*'()")


def _base_url(base_url: Optional[str]) -> str:
    return (base_url or os.environ.get("HUMANLESS_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")


def mint_sandbox_key(
    *, base_url: Optional[str] = None, http_client: Optional[httpx.Client] = None, timeout: float = 30.0
) -> Dict[str, Any]:
    """``POST /v1/sandbox/keys`` (no API key needed): a free 1-hour demo key.

    Sandbox identities are email/TOTP only (at most 5) and only receive mail from the Humanless demo app
    (``https://api.usehumanless.com/demo/acme``). Returns the JSON body; the secret is ``["key"]``.
    """
    url = f"{_base_url(base_url)}/v1/sandbox/keys"
    headers = {"accept": "application/json", "user-agent": "humanless-agent-tools"}
    if http_client is not None:
        res = http_client.post(url, headers=headers, timeout=timeout)
    else:
        with httpx.Client() as c:
            res = c.post(url, headers=headers, timeout=timeout)
    data: Any = None
    try:
        data = res.json() if res.content else None
    except ValueError:
        pass
    if not res.is_success:
        err = data.get("error") if isinstance(data, dict) else None
        err = err if isinstance(err, dict) else {}
        raise HumanlessError(
            res.status_code,
            str(err.get("code") or f"http_{res.status_code}"),
            str(err.get("message") or res.text[:200] or res.reason_phrase),
        )
    return dict(data or {})


class HumanlessAgentClient:
    """The client the framework tools call. Wraps a :class:`humanless.Humanless` instance.

    :param api_key: Default: ``HUMANLESS_API_KEY``. Prefer a scoped per-agent key.
    :param base_url: Default: ``HUMANLESS_BASE_URL`` or ``https://api.usehumanless.com``.
    :param client: A ready :class:`humanless.Humanless` (overrides ``api_key`` / ``base_url``).
    :param http_client: Custom ``httpx.Client`` passed to the SDK (proxies, tests).
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        client: Optional[Humanless] = None,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.hl = client if client is not None else Humanless(api_key, base_url=base_url, http_client=http_client)

    # ---- raw request for endpoints the SDK (humanless 0.1.x) does not wrap yet -----------------------------
    def _request(self, method: str, path: str, body: Any = None) -> Any:
        # Same auth/headers/error mapping as the SDK's own methods (HumanlessError on non-2xx).
        return self.hl._request(method, path, body)  # noqa: SLF001

    # ---- identities (SDK) -----------------------------------------------------------------------------------
    def create_identity(
        self,
        channels: Sequence[str],
        *,
        domain: Optional[str] = None,
        ttl_seconds: Optional[int] = None,
        declared_platforms: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        if declared_platforms:
            # humanless 0.1.x's create_identity has no declared_platforms parameter: same endpoint, raw body.
            body: Dict[str, Any] = {"channels": list(channels), "declared_platforms": list(declared_platforms)}
            if domain is not None:
                body["domain"] = domain
            if ttl_seconds is not None:
                body["ttl_seconds"] = ttl_seconds
            return dict(self._request("POST", "/v1/identities", body))
        return dict(self.hl.create_identity(list(channels), domain=domain, ttl_seconds=ttl_seconds))  # type: ignore[arg-type]

    def get_identity(self, identity_id: str) -> Dict[str, Any]:
        return dict(self.hl.get_identity(identity_id))

    def list_identities(
        self, *, status: Optional[str] = None, limit: Optional[int] = None, cursor: Optional[str] = None
    ) -> Dict[str, Any]:
        return dict(self.hl.list_identities(status=status, limit=limit, cursor=cursor))

    def delete_identity(self, identity_id: str) -> Dict[str, Any]:
        return dict(self.hl.delete_identity(identity_id))

    def wait_for_message(
        self, identity_id: str, *, channel: str = "any", timeout: float = 30, since_ms: Optional[int] = None
    ) -> Dict[str, Any]:
        """Raises :class:`humanless.HumanlessTimeoutError` when nothing arrives in time."""
        return dict(self.hl.wait_for_message(identity_id, channel=channel, timeout=timeout, since=since_ms))  # type: ignore[arg-type]

    # ---- TOTP and imported authenticators -------------------------------------------------------------------
    def get_totp(
        self, identity_id: str, *, authenticator_id: Optional[str] = None, issuer: Optional[str] = None
    ) -> Dict[str, Any]:
        if authenticator_id is None and issuer is None:
            return dict(self.hl.get_totp(identity_id))
        q = {k: v for k, v in {"authenticator_id": authenticator_id, "issuer": issuer}.items() if v is not None}
        return dict(self._request("GET", f"/v1/identities/{_seg(identity_id)}/totp?{urlencode(q)}"))

    def enroll_authenticator(
        self,
        identity_id: str,
        *,
        otpauth_uri: Optional[str] = None,
        secret: Optional[str] = None,
        qr_image: Optional[str] = None,
        issuer: Optional[str] = None,
        label: Optional[str] = None,
        algorithm: Optional[str] = None,
        digits: Optional[int] = None,
        period: Optional[int] = None,
    ) -> Dict[str, Any]:
        body = {
            "otpauth_uri": otpauth_uri,
            "secret": secret,
            "qr_image": qr_image,
            "issuer": issuer,
            "label": label,
            "algorithm": algorithm,
            "digits": digits,
            "period": period,
        }
        body = {k: v for k, v in body.items() if v is not None}
        return dict(self._request("POST", f"/v1/identities/{_seg(identity_id)}/authenticators", body))

    def list_authenticators(self, identity_id: str, *, include_revoked: bool = False) -> List[Dict[str, Any]]:
        qs = "?include_revoked=true" if include_revoked else ""
        return list(self._request("GET", f"/v1/identities/{_seg(identity_id)}/authenticators{qs}")["authenticators"])

    def _auth_path(self, identity_id: str, authenticator_id: str) -> str:
        return f"/v1/identities/{_seg(identity_id)}/authenticators/{_seg(authenticator_id)}"

    def get_authenticator_code(self, identity_id: str, authenticator_id: str) -> Dict[str, Any]:
        return dict(self._request("GET", f"{self._auth_path(identity_id, authenticator_id)}/code"))

    def revoke_authenticator(self, identity_id: str, authenticator_id: str) -> Dict[str, Any]:
        return dict(self._request("DELETE", self._auth_path(identity_id, authenticator_id)))

    def store_backup_codes(self, identity_id: str, authenticator_id: str, codes: Sequence[str]) -> Dict[str, Any]:
        path = f"{self._auth_path(identity_id, authenticator_id)}/backup_codes"
        return dict(self._request("POST", path, {"codes": list(codes)}))

    def count_backup_codes(self, identity_id: str, authenticator_id: str) -> Dict[str, Any]:
        return dict(self._request("GET", f"{self._auth_path(identity_id, authenticator_id)}/backup_codes"))

    def use_backup_code(self, identity_id: str, authenticator_id: str) -> Dict[str, Any]:
        return dict(self._request("POST", f"{self._auth_path(identity_id, authenticator_id)}/backup_codes/use"))

    def close(self) -> None:
        self.hl.close()
