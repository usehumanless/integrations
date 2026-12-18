"""Live end-to-end test: a real browser-use Agent, a real local Chrome, the real Humanless sandbox and the Acme demo app.

No LLM key needed: the model is a scripted Pydantic AI FunctionModel (browser-use 1.0 accepts any Pydantic AI Model as
llm=...). It calls the Humanless actions through the agent's real tool loop and drives the browser through the agent's
own Python REPL, exactly as an LLM would. Run with:  HUMANLESS_LIVE=1 uv run pytest -m live
"""

import json
import os
import re

import pytest
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from browser_use import Agent, Browser, Tools
from humanless_browser_use import HumanlessActions, create_sandbox_key

DEMO = "https://api.usehumanless.com/demo/acme"

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(os.environ.get("HUMANLESS_LIVE") != "1", reason="set HUMANLESS_LIVE=1 to run against the sandbox"),
]


def _returns(messages: list[ModelMessage]) -> list[ToolReturnPart]:
    return [p for m in messages for p in getattr(m, "parts", []) if isinstance(p, ToolReturnPart)]


def _text(part: ToolReturnPart) -> str:
    c = part.content
    if isinstance(c, list):  # the python tool returns [text, *screenshots]
        return "\n".join(x for x in c if isinstance(x, str))
    if isinstance(c, dict):
        return json.dumps(c, default=str)
    return str(c)


def _submit_totp(code: str) -> str:
    return (
        f"fill_input('#totp', {code!r})\n"
        "js(\"document.querySelector('button[type=submit]').click()\"); wait(1); wait_for_load()\n"
        "print(js('document.querySelector(\"main\").innerText'))"
    )


def scripted_model() -> FunctionModel:
    """What a good LLM does on the Acme demo, one tool call per turn."""
    state: dict = {}

    def step(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        done = _returns(messages)
        last = _text(done[-1]) if done else ""
        n = len(done)
        if os.environ.get("DEBUG_SCRIPT"):
            print(f"[turn {n}] {last[:300]!r}")
        if n == 0:
            call = ToolCallPart("create_verification_identity", {})
        elif n == 1:
            state["inbox"] = json.loads(last)
            call = ToolCallPart("python", {"code": (
                f"goto_url({DEMO!r}); wait_for_load()\n"
                f"fill_input('#email', {state['inbox']['email']!r})\n"
                "js(\"document.querySelector('button[type=submit]').click()\"); wait(1); wait_for_load()\n"
                "print(js('document.querySelector(\"h1\").textContent'))"
            )})
        elif n == 2:
            assert "Check your inbox" in last, last
            call = ToolCallPart("wait_for_verification_code", {"identity_id": state["inbox"]["identity_id"], "timeout_seconds": 60})
        elif n == 3:
            got = json.loads(last)
            state["code"] = got.get("code") or got["message"]["code"]  # REST action: top level; MCP: under "message"
            call = ToolCallPart("python", {"code": (
                f"fill_input('#code', {state['code']!r})\n"
                "js(\"document.querySelector('button[type=submit]').click()\"); wait(1); wait_for_load()\n"
                "print(js('document.querySelector(\"#otpauth-uri\").textContent'))"
            )})
        elif n == 4:
            uri = re.search(r"otpauth://\S+", last).group(0)
            call = ToolCallPart("enroll_authenticator", {"identity_id": state["inbox"]["identity_id"], "otpauth_uri": uri})
        elif n == 5 or state.get("phase") == "fresh":
            got = json.loads(last)
            if n == 5:
                state["authenticator_id"] = got["authenticator_id"]
            if got.get("seconds_remaining", 30) < 5 and state.get("phase") != "fresh":
                # a code with <5 s left may expire before the form posts: wait out the period, then ask again
                state["phase"] = "waiting"
                call = ToolCallPart("python", {"code": f"wait({got['seconds_remaining'] + 1}); print('period rolled')"})
            else:
                state["phase"] = "submitted"
                call = ToolCallPart("python", {"code": _submit_totp(got.get("code") or got["current_code"])})  # MCP: current_code
        elif state.get("phase") == "waiting":
            state["phase"] = "fresh"
            call = ToolCallPart("get_authenticator_code", {"identity_id": state["inbox"]["identity_id"],
                                                          "authenticator_id": state["authenticator_id"]})
        else:
            call = ToolCallPart("finish", {"result": last.strip()[:500], "success": "all set" in last})
        return ModelResponse(parts=[call])

    return FunctionModel(step, model_name="scripted-acme")


async def test_agent_signs_up_on_acme_with_humanless_actions():
    # sandbox keys are limited to 5 per hour per IP: reuse one with HUMANLESS_SANDBOX_KEY=hl_live_...
    key = os.environ.get("HUMANLESS_SANDBOX_KEY") or (await create_sandbox_key())["key"]
    humanless = HumanlessActions(key)
    tools = humanless.register(Tools())
    agent = Agent(
        "Create an account on the Acme demo app, verify the email and turn on 2FA.",
        llm=scripted_model(),
        browser=Browser("chromium", headless=True),
        tools=tools,
        judge=False,
    )
    try:
        history = await agent.run(max_steps=15, timeout=240)
    finally:
        await humanless.cleanup()
    result = str(history.final_result())
    assert "all set" in result, result
    assert "two-factor authentication turned on" in result
    assert humanless.created == []
