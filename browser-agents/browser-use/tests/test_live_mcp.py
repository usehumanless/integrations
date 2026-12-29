"""Live: Playwright owns Chrome, browser-use drives it over CDP, the agent's 2FA tools come from the real Humanless MCP
server, and Playwright checks the final page. Same scripted model as test_live_agent (no LLM key needed).

    HUMANLESS_LIVE=1 uv run playwright install chromium && HUMANLESS_LIVE=1 uv run pytest -m live
"""

import os
import tempfile

import pytest

from browser_use import Agent, Browser, Tools
from humanless_browser_use import HumanlessMCP, create_sandbox_key, devtools_url
from test_live_agent import scripted_model

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(os.environ.get("HUMANLESS_LIVE") != "1", reason="set HUMANLESS_LIVE=1 to run against the sandbox"),
]


async def test_agent_passes_email_code_and_totp_via_humanless_mcp():
    from playwright.async_api import async_playwright

    key = os.environ.get("HUMANLESS_SANDBOX_KEY") or (await create_sandbox_key())["key"]
    profile = tempfile.mkdtemp(prefix="hl-live-mcp-")
    async with HumanlessMCP(key) as humanless, async_playwright() as pw:
        names = {t.name for t in humanless.tools}
        assert {"create_verification_identity", "wait_for_verification_code", "enroll_authenticator",
                "get_authenticator_code", "delete_verification_identity"} <= names
        context = await pw.chromium.launch_persistent_context(profile, headless=True, args=["--remote-debugging-port=0"])
        try:
            agent = Agent(
                "Create an account on the Acme demo app, verify the email and turn on 2FA.",
                llm=scripted_model(),
                browser=Browser(cdp_url=await devtools_url(profile), keep_alive=True),  # keep the tab for Playwright
                tools=humanless.register(Tools()),
                judge=False,
            )
            history = await agent.run(max_steps=15, timeout=240)
            assert "two-factor authentication turned on" in str(history.final_result()), history.final_result()
            # the deterministic check: Playwright reads the page the agent left
            cdp = await pw.chromium.connect_over_cdp(await devtools_url(profile))  # sees every tab browser-use opened
            texts = [await p.locator("body").inner_text() for c in cdp.contexts for p in c.pages]
            assert any("two-factor authentication turned on" in t for t in texts), texts
            assert len(humanless.created) == 1
        finally:
            await context.close()
    assert humanless.created == []  # leaving the session deleted the identity
