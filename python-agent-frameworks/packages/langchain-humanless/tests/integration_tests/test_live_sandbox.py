"""Live: a LangChain toolkit on a free sandbox key runs the Humanless demo app's sign-up + email code + 2FA flow.
Runs only with HUMANLESS_LIVE=1. Deletes the identity it creates."""

import os

import pytest
from humanless_agent_tools.testing import DemoAcme, sandbox_key_for_tests
from langchain_humanless import HumanlessToolkit

pytestmark = [pytest.mark.live, pytest.mark.skipif(os.environ.get("HUMANLESS_LIVE") != "1", reason="set HUMANLESS_LIVE=1")]


def call(tool, **args):
    return tool.invoke({"name": tool.name, "args": args, "id": "live", "type": "tool_call"})


def test_langchain_tools_against_sandbox():
    tools = {t.name: t for t in HumanlessToolkit(api_key=sandbox_key_for_tests()).get_tools()}
    demo = DemoAcme()
    created = call(tools["create_verification_identity"], channels=["email"])
    assert created.status == "success", created.content
    iid, email = created.artifact["identity_id"], created.artifact["email"]
    try:
        demo.signup(email)
        msg = call(tools["wait_for_verification_code"], identity_id=iid, timeout_seconds=30)
        assert msg.artifact["status"] == "received", msg.content
        uri = demo.verify(email, msg.artifact["message"]["code"])
        enrolled = call(tools["enroll_authenticator"], identity_id=iid, otpauth_uri=uri)
        assert enrolled.status == "success", enrolled.content
        code = call(tools["get_authenticator_code"], identity_id=iid, authenticator_id=enrolled.artifact["authenticator_id"])
        assert demo.enable_2fa(email, code.artifact["code"])
    finally:
        assert call(tools["delete_verification_identity"], identity_id=iid).status == "success"
