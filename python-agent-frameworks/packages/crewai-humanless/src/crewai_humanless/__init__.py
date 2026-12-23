"""CrewAI tools for Humanless (identity for AI agents)."""

from crewai_humanless.tools import (
    TOOL_CLASSES,
    HumanlessBaseTool,
    HumanlessCreateIdentityTool,
    HumanlessDeleteIdentityTool,
    HumanlessEnrollAuthenticatorTool,
    HumanlessGetCodeTool,
    HumanlessGetAuthenticatorCodeTool,
    HumanlessGetTotpTool,
    HumanlessListAuthenticatorsTool,
    HumanlessListIdentitiesTool,
    HumanlessRevokeAuthenticatorTool,
    HumanlessStoreBackupCodesTool,
    HumanlessUseBackupCodeTool,
    HumanlessWaitForCodeTool,
    humanless_tools,
)

__version__ = "0.2.0"

__all__ = [
    "TOOL_CLASSES",
    "HumanlessBaseTool",
    "HumanlessCreateIdentityTool",
    "HumanlessDeleteIdentityTool",
    "HumanlessEnrollAuthenticatorTool",
    "HumanlessGetCodeTool",
    "HumanlessGetAuthenticatorCodeTool",
    "HumanlessGetTotpTool",
    "HumanlessListAuthenticatorsTool",
    "HumanlessListIdentitiesTool",
    "HumanlessRevokeAuthenticatorTool",
    "HumanlessStoreBackupCodesTool",
    "HumanlessUseBackupCodeTool",
    "HumanlessWaitForCodeTool",
    "__version__",
    "humanless_tools",
]
