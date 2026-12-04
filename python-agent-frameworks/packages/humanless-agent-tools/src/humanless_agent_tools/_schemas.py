"""Tool input schemas (pydantic v2) and the descriptions every framework adapter shares.

Names and wording mirror the Humanless remote MCP server (https://api.usehumanless.com/mcp), so an agent sees the
same tools whether it talks MCP, LangChain, LlamaIndex or CrewAI. SMS is not exposed (coming soon).
"""

from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

WAIT_DEFAULT_TIMEOUT_S = 30
WAIT_MAX_TIMEOUT_S = 60

Channel = Literal["email", "totp"]
WaitChannel = Literal["any", "email"]
Algorithm = Literal["SHA1", "SHA256", "SHA512"]


class D:
    """Parameter descriptions (also used verbatim by the LlamaIndex tool spec's ``Annotated`` parameters)."""

    identity_id = "identity_id returned by create_verification_identity."
    identity_id_auth = "identity_id the authenticator belongs to."
    channels = 'Which channels to provision: "email" (an inbox) and/or "totp" (an authenticator secret). Default ["email"].'
    ttl_seconds = "How long the identity lives before it expires (max 24 hours). Defaults to the server default (1 hour)."
    domain = "Email domain to use. Omit unless told to use a specific domain."
    wait_channel = 'Only wait for this channel. Default "any".'
    timeout_seconds = f"Seconds to wait (default {WAIT_DEFAULT_TIMEOUT_S}, max {WAIT_MAX_TIMEOUT_S})."
    since_unix_ms = (
        "Only return messages received at or after this Unix time in milliseconds "
        "(a time just before you triggered the message)."
    )
    authenticator_id = "An imported authenticator (from enroll_authenticator or list_authenticators)."
    issuer_pick = 'Pick the imported authenticator by issuer, e.g. "GitHub".'
    otpauth_uri = "otpauth://totp/Issuer:account?secret=...&issuer=..."
    secret = "Base32 setup key (spaces and lower case are fine)."
    qr_image_base64 = "Base64 PNG or JPEG of the QR code (a data: URL is fine), at most 2 MB."
    issuer = 'Service name, e.g. "GitHub" (taken from the URI/QR code when omitted).'
    label = "Account name, e.g. the email address used on the site."
    algorithm = "With secret only: SHA1, SHA256 or SHA512. Default SHA1."
    digits = "With secret only: 6 or 8. Default 6."
    period = "With secret only: seconds per code, default 30."
    codes = "The backup codes, in the order shown."
    include_ended = "Also list deleted and expired identities. Default false."
    limit = "Page size (default 50, max 200)."
    cursor = "next_cursor from the previous call, for the next page."


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateIdentityInput(_Args):
    channels: List[Channel] = Field(default_factory=lambda: ["email"], min_length=1, max_length=2, description=D.channels)
    ttl_seconds: Optional[int] = Field(default=None, gt=0, le=86400, description=D.ttl_seconds)
    domain: Optional[str] = Field(default=None, min_length=1, max_length=253, description=D.domain)


class WaitInput(_Args):
    identity_id: str = Field(description=D.identity_id)
    channel: WaitChannel = Field(default="any", description=D.wait_channel)
    timeout_seconds: float = Field(default=WAIT_DEFAULT_TIMEOUT_S, gt=0, le=WAIT_MAX_TIMEOUT_S, description=D.timeout_seconds)
    since_unix_ms: Optional[int] = Field(default=None, ge=0, description=D.since_unix_ms)


class IdentityInput(_Args):
    identity_id: str = Field(description=D.identity_id)


class GetTotpInput(_Args):
    identity_id: str = Field(description=D.identity_id)
    authenticator_id: Optional[str] = Field(default=None, max_length=64, description=D.authenticator_id)
    issuer: Optional[str] = Field(default=None, min_length=1, max_length=200, description=D.issuer_pick)


class EnrollAuthenticatorInput(_Args):
    identity_id: str = Field(description=D.identity_id_auth)
    otpauth_uri: Optional[str] = Field(default=None, max_length=4096, description=D.otpauth_uri)
    secret: Optional[str] = Field(default=None, max_length=512, description=D.secret)
    qr_image_base64: Optional[str] = Field(default=None, max_length=2_796_403, description=D.qr_image_base64)
    issuer: Optional[str] = Field(default=None, max_length=200, description=D.issuer)
    label: Optional[str] = Field(default=None, max_length=200, description=D.label)
    algorithm: Optional[Algorithm] = Field(default=None, description=D.algorithm)
    digits: Optional[Literal[6, 8]] = Field(default=None, description=D.digits)
    period: Optional[int] = Field(default=None, ge=10, le=300, description=D.period)

    @model_validator(mode="after")
    def _exactly_one_source(self) -> "EnrollAuthenticatorInput":
        n = sum(v is not None for v in (self.otpauth_uri, self.secret, self.qr_image_base64))
        if n != 1:
            raise ValueError("pass exactly one of otpauth_uri, secret or qr_image_base64")
        return self


class AuthenticatorInput(_Args):
    identity_id: str = Field(description=D.identity_id_auth)
    authenticator_id: str = Field(max_length=64, description=D.authenticator_id)


class GetAuthenticatorCodeInput(_Args):
    identity_id: str = Field(description=D.identity_id_auth)
    authenticator_id: Optional[str] = Field(default=None, max_length=64, description=D.authenticator_id)
    issuer: Optional[str] = Field(default=None, min_length=1, max_length=200, description=D.issuer_pick)

    @model_validator(mode="after")
    def _one_selector(self) -> "GetAuthenticatorCodeInput":
        if self.authenticator_id is None and self.issuer is None:
            raise ValueError("pass authenticator_id or issuer")
        return self


class StoreBackupCodesInput(_Args):
    identity_id: str = Field(description=D.identity_id_auth)
    authenticator_id: str = Field(max_length=64, description=D.authenticator_id)
    codes: List[str] = Field(min_length=1, max_length=50, description=D.codes)


class ListIdentitiesInput(_Args):
    include_ended: bool = Field(default=False, description=D.include_ended)
    limit: int = Field(default=50, ge=1, le=200, description=D.limit)
    cursor: Optional[str] = Field(default=None, description=D.cursor)
