"""Humanless custom actions for browser-use 1.0.

    from browser_use import Agent, Browser, Tools
    from humanless_browser_use import HumanlessActions

    tools = Tools()
    humanless = HumanlessActions()          # reads HUMANLESS_API_KEY
    humanless.register(tools)               # adds create_verification_identity, wait_for_verification_code, ...
                                            # (saved_logins=True also adds save_login / get_login)
    try:
        await Agent(task, llm=..., browser=Browser('chromium'), tools=tools).run()
    finally:
        await humanless.cleanup()           # deletes every identity the agent created

Use Humanless only for apps and accounts you own or are authorized to use or test.
"""

from ._actions import (
    ACTION_NAMES,
    DESCRIPTIONS,
    SAVED_LOGIN_ACTION_NAMES,
    SAVED_LOGIN_DESCRIPTIONS,
    SAVED_LOGINS_HINT,
    SYSTEM_HINT,
    HumanlessActions,
    create_sandbox_key,
    devtools_url,
)
from ._mcp import DEFAULT_MCP_URL, MCP_HINT, HumanlessMCP

__all__ = [
    "DEFAULT_MCP_URL",
    "MCP_HINT",
    "HumanlessMCP",
    "ACTION_NAMES",
    "DESCRIPTIONS",
    "SAVED_LOGIN_ACTION_NAMES",
    "SAVED_LOGIN_DESCRIPTIONS",
    "SAVED_LOGINS_HINT",
    "SYSTEM_HINT",
    "HumanlessActions",
    "create_sandbox_key",
    "devtools_url",
    "__version__",
]
__version__ = "0.2.0"
