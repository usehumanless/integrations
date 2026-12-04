"""Framework-agnostic Humanless tools for AI agents (shared by langchain-humanless, llama-index-tools-humanless
and crewai-humanless). Wraps the ``humanless`` Python SDK.

    from humanless_agent_tools import HumanlessAgentClient, TOOLS

    client = HumanlessAgentClient()  # reads HUMANLESS_API_KEY
    result = TOOLS["create_verification_identity"].run(client, {"channels": ["email"]})
    print(result.text, result.data)

Use only for apps and accounts you own or are authorized to use or test. Never create bulk or fake accounts or
bypass someone else's verification.
"""

from ._client import HumanlessAgentClient, mint_sandbox_key
from ._schemas import WAIT_DEFAULT_TIMEOUT_S, WAIT_MAX_TIMEOUT_S, D
from ._tools import TOOL_NAMES, TOOLS, USE_POLICY, ToolDef, ToolResult, error_result, select_tools

__version__ = "0.1.0"

__all__ = [
    "D",
    "HumanlessAgentClient",
    "TOOLS",
    "TOOL_NAMES",
    "ToolDef",
    "ToolResult",
    "USE_POLICY",
    "WAIT_DEFAULT_TIMEOUT_S",
    "WAIT_MAX_TIMEOUT_S",
    "__version__",
    "error_result",
    "mint_sandbox_key",
    "select_tools",
]
