"""LangChain tools for Humanless: one ``BaseTool`` per Humanless operation.

Tools return ``(content, artifact)`` (``response_format="content_and_artifact"``): ``content`` is the text the
model reads, ``artifact`` is the API's JSON. API errors raise ``ToolException`` and, with
``handle_tool_error=True`` (the default here), come back to the model as an error ``ToolMessage`` it can act on.
"""

from __future__ import annotations

from typing import Any, Dict, Literal, Optional, Tuple, Type

from humanless_agent_tools import TOOLS, HumanlessAgentClient, ToolDef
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
from langchain_core.callbacks import CallbackManagerForToolRun
from langchain_core.tools import ArgsSchema, BaseTool, ToolException
from pydantic import Field


class HumanlessBaseTool(BaseTool):
    """Base class: holds the Humanless client (``api_wrapper``, created from ``HUMANLESS_API_KEY`` by default)."""

    api_wrapper: HumanlessAgentClient = Field(default_factory=HumanlessAgentClient, exclude=True)
    response_format: Literal["content", "content_and_artifact"] = "content_and_artifact"
    handle_tool_error: bool = True

    @property
    def tool_def(self) -> ToolDef:
        return TOOLS[self.name]

    def _run(
        self, run_manager: Optional[CallbackManagerForToolRun] = None, **kwargs: Any
    ) -> Tuple[str, Dict[str, Any]]:
        result = self.tool_def.run(self.api_wrapper, kwargs)
        if result.is_error:
            raise ToolException(result.text)
        return result.text, result.data


def _d(name: str) -> str:
    return TOOLS[name].description


class HumanlessCreateIdentityTool(HumanlessBaseTool):
    """Create a disposable email inbox and/or TOTP secret (``create_verification_identity``)."""

    name: str = "create_verification_identity"
    description: str = _d("create_verification_identity")
    args_schema: Optional[ArgsSchema] = CreateIdentityInput


class HumanlessWaitForCodeTool(HumanlessBaseTool):
    """Block until the next email arrives and return the parsed OTP / magic link (``wait_for_verification_code``)."""

    name: str = "wait_for_verification_code"
    description: str = _d("wait_for_verification_code")
    args_schema: Optional[ArgsSchema] = WaitInput


class HumanlessGetTotpTool(HumanlessBaseTool):
    """Current TOTP code of an identity or an imported authenticator (``get_totp_code``)."""

    name: str = "get_totp_code"
    description: str = _d("get_totp_code")
    args_schema: Optional[ArgsSchema] = GetTotpInput


class HumanlessEnrollAuthenticatorTool(HumanlessBaseTool):
    """Import a 2FA authenticator from an otpauth:// URI, base32 secret or QR image (``enroll_authenticator``)."""

    name: str = "enroll_authenticator"
    description: str = _d("enroll_authenticator")
    args_schema: Optional[ArgsSchema] = EnrollAuthenticatorInput


class HumanlessListAuthenticatorsTool(HumanlessBaseTool):
    """List an identity's imported authenticators, never secrets (``list_authenticators``)."""

    name: str = "list_authenticators"
    description: str = _d("list_authenticators")
    args_schema: Optional[ArgsSchema] = ListAuthenticatorsInput


class HumanlessGetAuthenticatorCodeTool(HumanlessBaseTool):
    """Current code of an imported authenticator (``get_authenticator_code``)."""

    name: str = "get_authenticator_code"
    description: str = _d("get_authenticator_code")
    args_schema: Optional[ArgsSchema] = GetAuthenticatorCodeInput


class HumanlessStoreBackupCodesTool(HumanlessBaseTool):
    """Store the recovery codes a site showed when 2FA was turned on (``store_backup_codes``)."""

    name: str = "store_backup_codes"
    description: str = _d("store_backup_codes")
    args_schema: Optional[ArgsSchema] = StoreBackupCodesInput


class HumanlessUseBackupCodeTool(HumanlessBaseTool):
    """Hand out the next unused backup code and mark it used (``use_backup_code``)."""

    name: str = "use_backup_code"
    description: str = _d("use_backup_code")
    args_schema: Optional[ArgsSchema] = UseBackupCodeInput


class HumanlessRevokeAuthenticatorTool(HumanlessBaseTool):
    """Destroy an imported authenticator and its backup codes (``revoke_authenticator``)."""

    name: str = "revoke_authenticator"
    description: str = _d("revoke_authenticator")
    args_schema: Optional[ArgsSchema] = AuthenticatorInput


class HumanlessDeleteIdentityTool(HumanlessBaseTool):
    """Delete an identity when done (``delete_verification_identity``)."""

    name: str = "delete_verification_identity"
    description: str = _d("delete_verification_identity")
    args_schema: Optional[ArgsSchema] = IdentityInput


class HumanlessListIdentitiesTool(HumanlessBaseTool):
    """List the identities this key can use (``list_identities``)."""

    name: str = "list_identities"
    description: str = _d("list_identities")
    args_schema: Optional[ArgsSchema] = ListIdentitiesInput


#: Tool class per shared tool name, in toolkit order.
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

