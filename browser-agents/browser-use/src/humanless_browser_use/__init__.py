"""Humanless custom actions for browser-use 1.0.

    from browser_use import Agent, Browser, Tools
    from humanless_browser_use import HumanlessActions

    tools = Tools()
    humanless = HumanlessActions()          # reads HUMANLESS_API_KEY
    humanless.register(tools)               # adds create_verification_identity, wait_for_verification_code, ...
    try:
        await Agent(task, llm=..., browser=Browser('chromium'), tools=tools).run()
    finally:
        await humanless.cleanup()           # deletes every identity the agent created

Use Humanless only for apps and accounts you own or are authorized to use or test.
"""

from ._actions import ACTION_NAMES, DESCRIPTIONS, SYSTEM_HINT, HumanlessActions, create_sandbox_key

__all__ = ["ACTION_NAMES", "DESCRIPTIONS", "SYSTEM_HINT", "HumanlessActions", "create_sandbox_key", "__version__"]
__version__ = "0.1.0"
