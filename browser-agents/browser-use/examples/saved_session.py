"""browser-use + Humanless saved logins: the agent signs up once, later runs start already signed in.

    APP_URL=http://localhost:3000 HUMANLESS_API_KEY=hl_live_... uv run --with playwright python examples/saved_session.py
    # prints HUMANLESS_IDENTITY_ID=...; run again with it set to reuse the identity, its password and its session:
    HUMANLESS_IDENTITY_ID=<id> APP_URL=http://localhost:3000 uv run --with playwright python examples/saved_session.py

How it fits together:
- Playwright owns the browser (a persistent Chrome profile with a DevTools port); browser-use drives the same Chrome
  over CDP (Browser(cdp_url=...)). browser-use 1.0 has no storage_state option, so the session is moved in and out with
  Playwright's BrowserContext: humanless.restore_session(...) before the agent starts, humanless.save_session(...) after.
- The agent gets save_login / get_login: it generates its password at sign-up (save_login with generate_password) and
  reads it back if the site asks it to sign in again (get_login needs a key with the "secrets" permission; your
  account's default keys have it).
- Saved logins and sessions live as long as the identity (at most 24 hours today; demo sandbox keys can't use them).

APP_URL must be your own app, or one you have permission to test. Model: browser-use's default, or LLM=<model string>.
"""

import asyncio
import os
import tempfile
from urllib.parse import urlsplit

from browser_use import Agent, Browser, Tools
from playwright.async_api import async_playwright

from humanless_browser_use import SAVED_LOGINS_HINT, SYSTEM_HINT, HumanlessActions, devtools_url

APP_URL = os.environ["APP_URL"].rstrip("/")
ORIGIN = "{0.scheme}://{0.netloc}".format(urlsplit(APP_URL))

SIGN_UP = f"""Go to {APP_URL} and create an account for identity {{identity_id}} with email {{email}}.
1. Before submitting the sign-up form, call save_login with identity_id "{{identity_id}}", origin "{ORIGIN}",
   username "{{email}}" and generate_password=true, and type the password it returns.
2. If the site sends a verification code, call wait_for_verification_code with the identity_id and enter it.
3. Finish on the signed-in page and report the text that shows you are signed in."""

RESUME = f"""Go to {APP_URL}. You should already be signed in as {{email}} (a saved session was restored).
If the site asks you to sign in, call get_login with identity_id "{{identity_id}}" and origin "{ORIGIN}" and use it.
Report the text that shows you are signed in."""


async def main() -> None:
    humanless = HumanlessActions()  # HUMANLESS_API_KEY (a real key: sandbox keys can't save logins)
    tools = humanless.register(Tools(), saved_logins=True)

    identity_id = os.environ.get("HUMANLESS_IDENTITY_ID")
    if identity_id:
        email = os.environ.get("HUMANLESS_IDENTITY_EMAIL", "the identity's email")
    else:
        idn = await humanless.create_verification_identity(ttl_seconds=24 * 3600)
        identity_id, email = idn["identity_id"], idn["email"]
        humanless.created.clear()  # keep it after this run, so the next run can reuse it
        print(f"HUMANLESS_IDENTITY_ID={identity_id}\nHUMANLESS_IDENTITY_EMAIL={email}")

    profile = tempfile.mkdtemp(prefix="hl-browser-use-")
    async with async_playwright() as pw:
        context = await pw.chromium.launch_persistent_context(
            profile, headless=os.environ.get("HEADLESS", "1") == "1", args=["--remote-debugging-port=0"]
        )
        try:
            restored = await humanless.restore_session(identity_id, ORIGIN, context)
            print("Restored the saved session." if restored else "No saved session: the agent signs up.")
            task = (RESUME if restored else SIGN_UP).format(identity_id=identity_id, email=email)
            agent = Agent(
                task,
                llm=os.environ.get("LLM"),
                browser=Browser(cdp_url=await devtools_url(profile)),
                tools=tools,
                extend_system_message=SYSTEM_HINT + SAVED_LOGINS_HINT,
            )
            history = await agent.run(max_steps=25)
            print(history.final_result())
            saved = await humanless.save_session(identity_id, ORIGIN, context)
            print(f"Saved the session ({saved['cookie_count']} cookies, available until {saved['available_until']}).")
        finally:
            await context.close()


if __name__ == "__main__":
    asyncio.run(main())
