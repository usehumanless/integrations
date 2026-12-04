"""browser-use + Humanless: an LLM agent signs up on the Acme demo app, verifies the email code and turns on 2FA.

    uv run python examples/acme_signup.py

Model: browser-use's default (bu-4.0, needs BROWSER_USE_API_KEY or `browser-use login`), or set LLM to any model
string browser-use accepts, e.g. LLM=anthropic:<model> with ANTHROPIC_API_KEY, LLM=openai:<model> with OPENAI_API_KEY.
Humanless: uses HUMANLESS_API_KEY if set, else mints a free 1-hour sandbox key (it can only receive the demo's mail).

Use Humanless only for apps and accounts you own or are authorized to use or test.
"""

import asyncio
import os

from browser_use import Agent, Browser, Tools

from humanless_browser_use import SYSTEM_HINT, HumanlessActions, create_sandbox_key

DEMO_URL = "https://api.usehumanless.com/demo/acme"

TASK = f"""Go to {DEMO_URL} and create an Acme account.
1. Call create_verification_identity and sign up with the email it returns.
2. After submitting, call wait_for_verification_code with the identity_id and enter the code.
3. On the "Turn on two-factor authentication" page, read the otpauth:// URI shown on the page, call
   enroll_authenticator with it, and enter the code it returns (if seconds_remaining is under 5, call
   get_authenticator_code for a fresh one first).
4. Finish with the final page's confirmation text."""


async def main() -> None:
    api_key = os.environ.get("HUMANLESS_API_KEY") or (await create_sandbox_key())["key"]
    humanless = HumanlessActions(api_key)
    tools = humanless.register(Tools())

    agent = Agent(
        TASK,
        llm=os.environ.get("LLM"),  # None -> browser-use's default model
        browser=Browser("chromium", headless=os.environ.get("HEADLESS", "1") == "1"),
        tools=tools,
        extend_system_message=SYSTEM_HINT,
    )
    try:
        history = await agent.run(max_steps=25)
        print(history.final_result())
    finally:
        await humanless.cleanup()  # delete every identity the agent created


if __name__ == "__main__":
    asyncio.run(main())
