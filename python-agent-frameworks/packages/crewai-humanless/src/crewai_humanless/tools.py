"""CrewAI tools for Humanless (crewai_tools style: one ``BaseTool`` subclass per operation, ``args_schema``,
``env_vars``). Use only for apps and accounts you own or are authorized to use or test."""

from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Literal, Optional, Sequence, Type

from crewai.tools import BaseTool, EnvVar
from humanless import Humanless, HumanlessError, HumanlessTimeoutError
from humanless_agent_tools import TOOLS, HumanlessAgentClient, mint_sandbox_key, select_tools
from humanless_agent_tools._tools import _code_text, _message_text, error_result
from humanless_agent_tools._schemas import (
    AuthenticatorInput,
    CreateIdentityInput,
    EnrollAuthenticatorInput,
    GetAuthenticatorCodeInput,
    GetTotpInput,
    IdentityInput,
    ListAuthenticatorsInput,
    ListIdentitiesInput,
    StoreBackupCodesInput,
    UseBackupCodeInput,
    WaitInput,
)
from pydantic import BaseModel, Field, PrivateAttr


def _env_vars() -> List[EnvVar]:
    return [
        EnvVar(
            name="HUMANLESS_API_KEY",
            description="Humanless API key (prefer a scoped per-agent key)",
            required=True,
        ),
        EnvVar(
            name="HUMANLESS_BASE_URL",
            description="API base URL",
            required=False,
            default="https://api.usehumanless.com",
        ),
    ]


class HumanlessBaseTool(BaseTool):
    """Base class: shares one :class:`HumanlessAgentClient`. API errors are returned as text
    (``Error <status> <code>: ...``) so the agent can read and recover."""

    api_key: Optional[str] = Field(default=None, exclude=True, repr=False)
    base_url: Optional[str] = None
    env_vars: List[EnvVar] = Field(default_factory=_env_vars)
    package_dependencies: List[str] = Field(default_factory=lambda: ["humanless"])

    _client: Optional[HumanlessAgentClient] = PrivateAttr(default=None)

    def __init__(self, client: Any = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        if isinstance(client, HumanlessAgentClient):
            self._client = client
        elif isinstance(client, Humanless):
            self._client = HumanlessAgentClient(client=client)
        elif client is not None:
            raise TypeError("client must be a humanless.Humanless or HumanlessAgentClient")

    @property
    def client(self) -> HumanlessAgentClient:
        if self._client is None:  # lazily, so the tool can be declared before the key is set
            self._client = HumanlessAgentClient(self.api_key, base_url=self.base_url)
        return self._client

    def _run(self, **kwargs: Any) -> str:
        args = {k: v for k, v in kwargs.items() if v is not None}
        return TOOLS[self.name].run(self.client, args).text

    async def _arun(self, **kwargs: Any) -> str:
        return await asyncio.to_thread(self._run, **kwargs)


def _d(name: str) -> str:
    return TOOLS[name].description


class HumanlessCreateIdentityTool(HumanlessBaseTool):
    name: str = "create_verification_identity"
    description: str = _d("create_verification_identity")
    args_schema: Type[BaseModel] = CreateIdentityInput


class HumanlessWaitForCodeTool(HumanlessBaseTool):
    name: str = "wait_for_verification_code"
    description: str = _d("wait_for_verification_code")
    args_schema: Type[BaseModel] = WaitInput


class HumanlessGetTotpTool(HumanlessBaseTool):
    name: str = "get_totp_code"
    description: str = _d("get_totp_code")
    args_schema: Type[BaseModel] = GetTotpInput


class HumanlessEnrollAuthenticatorTool(HumanlessBaseTool):
    name: str = "enroll_authenticator"
    description: str = _d("enroll_authenticator")
    args_schema: Type[BaseModel] = EnrollAuthenticatorInput


class HumanlessListAuthenticatorsTool(HumanlessBaseTool):
    name: str = "list_authenticators"
    description: str = _d("list_authenticators")
    args_schema: Type[BaseModel] = ListAuthenticatorsInput


class HumanlessGetAuthenticatorCodeTool(HumanlessBaseTool):
    name: str = "get_authenticator_code"
    description: str = _d("get_authenticator_code")
    args_schema: Type[BaseModel] = GetAuthenticatorCodeInput


class HumanlessStoreBackupCodesTool(HumanlessBaseTool):
    name: str = "store_backup_codes"
    description: str = _d("store_backup_codes")
    args_schema: Type[BaseModel] = StoreBackupCodesInput
    keep_across_turns: bool = False  # the codes are secrets


class HumanlessUseBackupCodeTool(HumanlessBaseTool):
    name: str = "use_backup_code"
    description: str = _d("use_backup_code")
    args_schema: Type[BaseModel] = UseBackupCodeInput
    keep_across_turns: bool = False  # the code is a secret


class HumanlessRevokeAuthenticatorTool(HumanlessBaseTool):
    name: str = "revoke_authenticator"
    description: str = _d("revoke_authenticator")
    args_schema: Type[BaseModel] = AuthenticatorInput


class HumanlessDeleteIdentityTool(HumanlessBaseTool):
    name: str = "delete_verification_identity"
    description: str = _d("delete_verification_identity")
    args_schema: Type[BaseModel] = IdentityInput


class HumanlessListIdentitiesTool(HumanlessBaseTool):
    name: str = "list_identities"
    description: str = _d("list_identities")
    args_schema: Type[BaseModel] = ListIdentitiesInput


TOOL_CLASSES: Dict[str, Type[HumanlessBaseTool]] = {
    "create_verification_identity": HumanlessCreateIdentityTool,
    "wait_for_verification_code": HumanlessWaitForCodeTool,
    "get_totp_code": HumanlessGetTotpTool,
    "enroll_authenticator": HumanlessEnrollAuthenticatorTool,
    "list_authenticators": HumanlessListAuthenticatorsTool,
    "get_authenticator_code": HumanlessGetAuthenticatorCodeTool,
    "store_backup_codes": HumanlessStoreBackupCodesTool,
    "use_backup_code": HumanlessUseBackupCodeTool,
    "revoke_authenticator": HumanlessRevokeAuthenticatorTool,
    "delete_verification_identity": HumanlessDeleteIdentityTool,
    "list_identities": HumanlessListIdentitiesTool,
}


def humanless_tools(
    api_key: Optional[str] = None,
    *,
    base_url: Optional[str] = None,
    client: Any = None,
    include: Optional[Sequence[str]] = None,
    exclude: Optional[Sequence[str]] = None,
    sandbox: bool = False,
) -> List[HumanlessBaseTool]:
    """All Humanless tools sharing one client, ready for ``Agent(tools=...)``.

    :param sandbox: Mint a free 1-hour sandbox key (email/TOTP only; only receives mail from the Humanless demo app).
    """
    if sandbox:
        api_key = mint_sandbox_key(base_url=base_url)["key"]
    if client is None:
        client = HumanlessAgentClient(api_key, base_url=base_url)
    return [TOOL_CLASSES[d.name](client=client, base_url=base_url) for d in select_tools(include, exclude)]


# ---- humanless_get_code: one tool, every channel -----------------------------------------------------------------

GET_CODE_DESCRIPTION = (
    "Get the current verification code for an identity in one call, whatever the site sends: "
    'channel "email" or "sms" waits for the next message and returns the parsed OTP code and/or magic link; '
    'channel "totp" returns the current authenticator code (the identity\'s own secret, or an imported '
    'authenticator by authenticator_id or issuer); "any" (default) waits for the next email or SMS. '
    "Submit the sign-up or login form before calling it for email/SMS. "
    "Use only for apps and accounts you own or are authorized to use or test."
)


class GetCodeInput(BaseModel):
    model_config = {"extra": "forbid"}

    identity_id: str = Field(description="Identity ID from create_verification_identity or list_identities")
    channel: Literal["any", "email", "sms", "totp"] = Field(
        default="any", description='Where the code comes from: "email", "sms", "totp", or "any" (email or SMS)'
    )
    timeout_seconds: float = Field(
        default=60, gt=0, le=300, description="email/sms only: how long to wait for the message (max 300)"
    )
    since_unix_ms: Optional[int] = Field(
        default=None, ge=0, description="email/sms only: ignore messages received before this time (Unix ms)"
    )
    authenticator_id: Optional[str] = Field(
        default=None, max_length=64, description="totp only: an imported authenticator's ID"
    )
    issuer: Optional[str] = Field(
        default=None, min_length=1, max_length=200, description="totp only: pick the imported authenticator by issuer"
    )


class HumanlessGetCodeTool(HumanlessBaseTool):
    """One tool for email OTP / magic link, SMS OTP and TOTP: one Humanless REST call per invocation
    (``GET /v1/identities/{id}/messages/wait`` or ``GET /v1/identities/{id}/totp``)."""

    name: str = "humanless_get_code"
    description: str = GET_CODE_DESCRIPTION
    args_schema: Type[BaseModel] = GetCodeInput

    def _run(self, **kwargs: Any) -> str:
        a = GetCodeInput(**{k: v for k, v in kwargs.items() if v is not None})
        try:
            if a.channel == "totp":
                t = self.client.get_totp(a.identity_id, authenticator_id=a.authenticator_id, issuer=a.issuer)
                return _code_text(t, "TOTP code")
            msg = self.client.wait_for_message(
                a.identity_id, channel=a.channel, timeout=a.timeout_seconds, since_ms=a.since_unix_ms
            )
        except HumanlessTimeoutError:
            return (
                f"No {'email or SMS' if a.channel == 'any' else a.channel} message arrived within "
                f"{a.timeout_seconds:g} seconds. Make sure the form was submitted, then call humanless_get_code "
                "again with the same identity_id."
            )
        except HumanlessError as e:
            return error_result(e).text
        return _message_text(msg)
