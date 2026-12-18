"""browser-use + Playwright + Humanless MCP: an agent gets through an email-code and TOTP 2FA flow on its own.

    uv run --with playwright python examples/mcp_login.py          # first time: uv run --with playwright playwright install chromium

- Playwright owns the browser: a Chrome profile with a DevTools port. Your own code can log in, load cookies or check
  the page with Playwright before and after the agent runs.
- browser-use drives the same Chrome over CDP (Browser(cdp_url=...)).
- The agent's 2FA tools come from the Humanless MCP server (https://api.usehumanless.com/mcp): HumanlessMCP lists the
  server's tools and hands each one to browser-use as an action, so the agent calls create_verification_identity,
  wait_for_verification_code, enroll_authenticator, get_authenticator_code, ... exactly as Claude or Cursor would.
- After the run, Playwright checks the page itself: the run passes only if the site says 2FA is on.

Model: browser-use's default (BROWSER_USE_API_KEY), or LLM=anthropic:<model> / LLM=openai:<model> with that key.
Humanless: HUMANLESS_API_KEY, or a free 1-hour sandbox key minted here (it only receives the demo app's mail).
Site: the public Acme demo app. Point APP_URL and TASK at your own app (or one you are authorized to test).
Get a key that works on any site: https://usehumanless.com/signup?utm_source=gh-integrations&utm_medium=example&utm_campaign=browser-use-mcp
"""

import asyncio
import os
import sys
import tempfile

from browser_use import Agent, Browser, Tools
from playwright.async_api import async_playwright

from humanless_browser_use import MCP_HINT, HumanlessMCP, create_sandbox_key, devtools_url

APP_URL = os.environ.get("APP_URL", "https://api.usehumanless.com/demo/acme")

TASK = f"""Go to {APP_URL} and create an account, then turn on two-factor authentication.
1. Call create_verification_identity and sign up with the email it returns.
2. Call wait_for_verification_code with the identity_id and enter the emailed code.
3. On the two-factor page, read the otpauth:// URI shown on the page, call enroll_authenticator with it and enter the
   code it returns (if seconds_remaining is under 5, call get_authenticator_code for a fresh one first).
4. Finish with the final page's confirmation text."""


async def main() -> int:
    api_key = os.environ.get("HUMANLESS_API_KEY") or (await create_sandbox_key())["key"]
    profile = tempfile.mkdtemp(prefix="hl-mcp-login-")

    async with HumanlessMCP(api_key) as humanless, async_playwright() as pw:
        tools = humanless.register(Tools())
        print("Humanless MCP tools:", ", ".join(t.name for t in humanless.tools))

        context = await pw.chromium.launch_persistent_context(
            profile, headless=os.environ.get("HEADLESS", "1") == "1", args=["--remote-debugging-port=0"]
        )
        try:
            agent = Agent(
                TASK,
                llm=os.environ.get("LLM"),  # None -> browser-use's default model
                browser=Browser(cdp_url=await devtools_url(profile)),
                tools=tools,
                extend_system_message=MCP_HINT,
            )
            history = await agent.run(max_steps=25)
            print("agent:", history.final_result())

            # Playwright, not the model, decides whether it worked
            cdp = await pw.chromium.connect_over_cdp(await devtools_url(profile))  # sees every tab browser-use opened
            texts = [await p.locator("body").inner_text() for c in cdp.contexts for p in c.pages]
            ok = any("two-factor authentication turned on" in t for t in texts)
            print("PASS: 2FA is on" if ok else "FAIL: the page does not say 2FA is on")
            return 0 if ok else 1
        finally:
            await context.close()
    # leaving `async with HumanlessMCP` deleted the identities the agent created


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
