"""browser-use + Humanless: an agent signs in to a site and gets past the 2FA step on its own.

    uv run python examples/login_2fa.py                       # demo: free 1-hour sandbox key, Acme demo app

Your own login (an account whose email, phone or authenticator you connected to a Humanless identity once):

    HUMANLESS_API_KEY=hl_live_... HUMANLESS_IDENTITY_ID=<id> APP_URL=https://app.example.com/login \\
    SITE_USERNAME=you@example.com SITE_PASSWORD=... uv run python examples/login_2fa.py

- The password goes in as browser-use `sensitive_data`: the model sees only <secret>site_password</secret>, and the
  value is typed only on APP_URL's origin.
- Right before it submits, the agent calls now_unix_ms (a real clock, not the model's guess) and passes that to
  wait_for_verification_code(since_unix_ms=...) so an older code in the inbox is never used. An authenticator-app site works too: get_authenticator_code.
- Demo mode: the Acme demo app has no separate sign-in page, so the agent creates the account and clears the same
  emailed-code step a login hits. A sandbox key only receives the demo app's mail.

Model: browser-use's default (BROWSER_USE_API_KEY), or LLM=anthropic:<model> / LLM=openai:<model> with that key.
Key that works on any site: https://usehumanless.com/signup?utm_source=gh-integrations&utm_medium=example&utm_campaign=browser-use-2fa-login

Use Humanless only for apps and accounts you own or are authorized to use or test.
"""

import asyncio
import os
import time
from typing import Mapping, Optional
from urllib.parse import urlsplit

from browser_use import Agent, Browser, Tools

from humanless_browser_use import SYSTEM_HINT, HumanlessActions, create_sandbox_key

DEMO_URL = "https://api.usehumanless.com/demo/acme"

DEMO_TASK = f"""Go to {DEMO_URL} and get into an Acme account.
1. Call create_verification_identity and sign up with the email it returns.
2. Right before you submit, call now_unix_ms and keep its unix_ms as since_unix_ms (never estimate the time yourself).
3. Call wait_for_verification_code with the identity_id and since_unix_ms, and enter the code.
4. Finish with the next page's heading."""

LOGIN_TASK = """Sign in at {app_url}.
1. Enter the username <secret>site_username</secret> and the password <secret>site_password</secret>.
2. Right before you submit, call now_unix_ms and keep its unix_ms as since_unix_ms (never estimate the time yourself).
3. If the site asks for a code sent by email or text, call wait_for_verification_code with identity_id "{identity_id}"
   and since_unix_ms, and enter the code (or open the url it returns, for a magic link). If it asks for an
   authenticator app code, call get_authenticator_code with that identity_id (if seconds_remaining is under 5, call it
   again for a fresh one).
4. Finish with the signed-in page's heading. Never print the password."""


def add_clock(tools: Tools) -> Tools:
    """Register now_unix_ms: the model can't know the time, so since_unix_ms comes from this machine's clock."""

    @tools.action("Return the current time as Unix milliseconds. Call it right before you submit the form that sends a "
                  "code, and pass unix_ms as since_unix_ms to wait_for_verification_code.")
    async def now_unix_ms() -> dict:
        return {"unix_ms": int(time.time() * 1000)}

    return tools


def plan(env: Mapping[str, str]) -> tuple[str, Optional[dict]]:
    """(task, sensitive_data) for this run: your login if HUMANLESS_IDENTITY_ID + APP_URL are set, else the demo."""
    identity_id, app_url = env.get("HUMANLESS_IDENTITY_ID"), env.get("APP_URL")
    if not (identity_id and app_url):
        return DEMO_TASK, None
    missing = [k for k in ("HUMANLESS_API_KEY", "SITE_USERNAME", "SITE_PASSWORD") if not env.get(k)]
    if missing:
        raise SystemExit(f"login mode needs {', '.join(missing)} (sandbox keys only reach the demo app)")
    origin = "{0.scheme}://{0.netloc}".format(urlsplit(app_url))
    secrets = {"site_username": env["SITE_USERNAME"], "site_password": env["SITE_PASSWORD"]}
    return LOGIN_TASK.format(app_url=app_url, identity_id=identity_id), {origin: secrets}


async def main() -> None:
    task, sensitive_data = plan(os.environ)
    api_key = os.environ.get("HUMANLESS_API_KEY") or (await create_sandbox_key())["key"]
    humanless = HumanlessActions(api_key)

    agent = Agent(
        task,
        llm=os.environ.get("LLM"),  # None -> browser-use's default model
        browser=Browser("chromium", headless=os.environ.get("HEADLESS", "1") == "1"),
        tools=add_clock(humanless.register(Tools())),
        sensitive_data=sensitive_data,
        extend_system_message=SYSTEM_HINT,
    )
    try:
        history = await agent.run(max_steps=20)
        print(history.final_result())
    finally:
        await humanless.cleanup()  # deletes identities the agent created this run, never your HUMANLESS_IDENTITY_ID


if __name__ == "__main__":
    asyncio.run(main())
