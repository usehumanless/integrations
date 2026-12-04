"""Tool input schemas (pydantic v2) and the descriptions every framework adapter shares.

Names and wording are verbatim from the Humanless remote MCP server (https://api.usehumanless.com/mcp), so an agent sees the
same tools whether it talks MCP, LangChain, LlamaIndex or CrewAI. SMS is not exposed (coming soon).
"""

from __future__ import annotations

from typing import Annotated, Any, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

WAIT_DEFAULT_TIMEOUT_S = 30
WAIT_MAX_TIMEOUT_S = 60

Channel = Literal["email", "totp"]
WaitChannel = Literal["any", "email"]
Algorithm = Literal["SHA1", "SHA256", "SHA512"]


class D:
    """Parameter descriptions, verbatim from the Humanless MCP server's tools/list (also used by the LlamaIndex tool
    spec's ``Annotated`` parameters). Where the MCP server words a parameter differently per tool, there is one
    attribute per wording."""

    identity_id = "identity_id returned by create_verification_identity."
    identity_id_auth = "identity_id the authenticator belongs to."
    identity_id_list = "identity_id to list."
    channels = 'Which channels to provision. Default ["email"].'
    ttl_seconds = "How long the identity lives before it expires. Defaults to the server default."
    domain = "Email domain to use. Omit unless told to use a specific domain."
    declared_platforms = (
        "Consumer platforms (watch-list ids such as google, apple, microsoft, meta, amazon) on which this identity is "
        "the account owner's OWN account or test account. Only with an account-wide key. Omit for your own apps."
    )
    wait_channel = 'Only wait for this channel. Default "any".'
    timeout_seconds = f"Seconds to wait (default {WAIT_DEFAULT_TIMEOUT_S}, max {WAIT_MAX_TIMEOUT_S})."
    since_unix_ms = "Only return messages received at or after this Unix time in milliseconds."
    # get_totp_code
    authenticator_id = "An imported authenticator (from list_authenticators)."
    issuer_pick = 'Pick the imported authenticator by issuer, e.g. "GitHub".'
    # get_authenticator_code / revoke_authenticator
    authenticator_id_any = "From enroll_authenticator or list_authenticators."
    issuer_alt = 'Alternative to authenticator_id, e.g. "GitHub".'
    # store_backup_codes / use_backup_code
    authenticator_id_enrolled = "From enroll_authenticator."
    authenticator_id_listed = "From list_authenticators."
    otpauth_uri = "otpauth://totp/Issuer:account?secret=...&issuer=..."
    secret = "Base32 setup key (spaces and lower case are fine)."
    qr_image_base64 = "Base64 PNG or JPEG of the QR code (a data: URL is fine), at most 2 MB."
    issuer = 'Service name, e.g. "GitHub" (taken from the URI/QR code when omitted).'
    label = "Account name, e.g. the email address used on the site."
    algorithm = "With secret only: SHA1, SHA256 or SHA512 (any case, SHA-256 is fine). Default SHA1."
    digits = "With secret only. Default 6."
    period = "With secret only. Seconds per code, default 30."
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
    declared_platforms: Optional[List[Annotated[str, StringConstraints(min_length=1, max_length=40)]]] = Field(
        default=None, max_length=5, description=D.declared_platforms
    )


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

    @field_validator("algorithm", mode="before")
    @classmethod
    def _normalize_algorithm(cls, v: Any) -> Any:
        # "any case, SHA-256 is fine" (same as the MCP server)
        return v.upper().replace("-", "") if isinstance(v, str) else v

    @model_validator(mode="after")
    def _exactly_one_source(self) -> "EnrollAuthenticatorInput":
        n = sum(v is not None for v in (self.otpauth_uri, self.secret, self.qr_image_base64))
        if n != 1:
            raise ValueError("pass exactly one of otpauth_uri, secret or qr_image_base64")
        return self


class ListAuthenticatorsInput(_Args):
    identity_id: str = Field(description=D.identity_id_list)


class AuthenticatorInput(_Args):
    """revoke_authenticator."""

    identity_id: str = Field(description=D.identity_id_auth)
    authenticator_id: str = Field(max_length=64, description=D.authenticator_id_any)


class UseBackupCodeInput(_Args):
    identity_id: str = Field(description=D.identity_id_auth)
    authenticator_id: str = Field(max_length=64, description=D.authenticator_id_listed)


class GetAuthenticatorCodeInput(_Args):
    identity_id: str = Field(description=D.identity_id_auth)
    authenticator_id: Optional[str] = Field(default=None, max_length=64, description=D.authenticator_id_any)
    issuer: Optional[str] = Field(default=None, min_length=1, max_length=200, description=D.issuer_alt)

    @model_validator(mode="after")
    def _one_selector(self) -> "GetAuthenticatorCodeInput":
        if self.authenticator_id is None and self.issuer is None:
            raise ValueError("pass authenticator_id or issuer")
        return self


class StoreBackupCodesInput(_Args):
    identity_id: str = Field(description=D.identity_id_auth)
    authenticator_id: str = Field(max_length=64, description=D.authenticator_id_enrolled)
    codes: List[str] = Field(min_length=1, max_length=50, description=D.codes)


class ListIdentitiesInput(_Args):
    include_ended: bool = Field(default=False, description=D.include_ended)
    limit: int = Field(default=50, ge=1, le=200, description=D.limit)
    cursor: Optional[str] = Field(default=None, description=D.cursor)
