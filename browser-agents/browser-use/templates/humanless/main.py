"""browser-use template: log in to a site you own and clear its 2FA prompt (authenticator, email or SMS code).

    cp .env.example .env   # HUMANLESS_API_KEY, LOGIN_URL, LOGIN_USERNAME, LOGIN_PASSWORD
    uv run main.py

The agent gets Humanless's tools over MCP (https://api.usehumanless.com/mcp): whichever second factor the site asks
for, it makes one call for the code. The authenticator, inbox or phone number is yours (or your client's), set up
once for that login in the Humanless dashboard. No key yet? A free sandbox key only works against the demo app.
"""

import asyncio
import os

from browser_use import Agent, Browser, ChatAnthropic, ChatBrowserUse, ChatGoogle, ChatOpenAI, Tools

from humanless_browser_use import MCP_HINT, HumanlessMCP, create_sandbox_key

LOGIN_URL = os.environ.get("LOGIN_URL", "https://api.usehumanless.com/demo/acme")

TASK = f"""Log in at {LOGIN_URL} as {os.environ.get("LOGIN_USERNAME", "the user in the task")} with the password
{os.environ.get("LOGIN_PASSWORD", "from the task")}. When the site asks for a second factor, get the code with the
Humanless tools instead of asking a person:
- authenticator app (6-digit TOTP): get_authenticator_code
- code by email or text message (SMS): wait_for_verification_code for the identity attached to this login, then type it in
Codes expire: if the site rejects one, fetch a fresh code once, then stop and report. Finish with the page text that
shows you are signed in."""


CHAT = {"anthropic": ChatAnthropic, "openai": ChatOpenAI, "google": ChatGoogle, "browser-use": ChatBrowserUse}


def make_llm(spec: str | None):
    """LLM=<provider>:<model> (anthropic, openai, google, browser-use) -> that Chat model object, using the
    provider's own key (ANTHROPIC_API_KEY, OPENAI_API_KEY, GOOGLE_API_KEY, BROWSER_USE_API_KEY).
    Unset -> browser-use's default model (bu-4.0 on BROWSER_USE_API_KEY)."""
    if not spec:
        return ChatBrowserUse()
    provider, sep, model = spec.partition(":")
    chat = CHAT.get(provider.strip().lower())
    if not sep or not model.strip() or chat is None:
        raise SystemExit(f"LLM={spec!r}: use <provider>:<model>, provider one of {', '.join(CHAT)}")
    return chat(model.strip())


async def main() -> None:
    key = os.environ.get("HUMANLESS_API_KEY") or (await create_sandbox_key())["key"]
    async with HumanlessMCP(key) as humanless:
        agent = Agent(
            TASK,
            llm=make_llm(os.environ.get("LLM")),
            browser=Browser(),
            tools=humanless.register(Tools()),
            extend_system_message=MCP_HINT,
        )
        history = await agent.run(max_steps=25)
        print(history.final_result())


if __name__ == "__main__":
    asyncio.run(main())
