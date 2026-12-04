"""LangChain integration for Humanless (identity for AI agents)."""

from importlib import metadata

from langchain_humanless.toolkit import HumanlessToolkit
from langchain_humanless.tools import (
    TOOL_CLASSES,
    HumanlessBaseTool,
    HumanlessCreateIdentityTool,
    HumanlessDeleteIdentityTool,
    HumanlessEnrollAuthenticatorTool,
    HumanlessGetAuthenticatorCodeTool,
    HumanlessGetTotpTool,
    HumanlessListAuthenticatorsTool,
    HumanlessListIdentitiesTool,
    HumanlessRevokeAuthenticatorTool,
    HumanlessStoreBackupCodesTool,
    HumanlessUseBackupCodeTool,
    HumanlessWaitForCodeTool,
)

try:
    __version__ = metadata.version(__package__)
except metadata.PackageNotFoundError:  # pragma: no cover
    __version__ = ""
del metadata

__all__ = [
    "TOOL_CLASSES",
    "HumanlessBaseTool",
    "HumanlessCreateIdentityTool",
    "HumanlessDeleteIdentityTool",
    "HumanlessEnrollAuthenticatorTool",
    "HumanlessGetAuthenticatorCodeTool",
    "HumanlessGetTotpTool",
    "HumanlessListAuthenticatorsTool",
    "HumanlessListIdentitiesTool",
    "HumanlessRevokeAuthenticatorTool",
    "HumanlessStoreBackupCodesTool",
    "HumanlessToolkit",
    "HumanlessUseBackupCodeTool",
    "HumanlessWaitForCodeTool",
    "__version__",
]
