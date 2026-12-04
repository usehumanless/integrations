"""Live end-to-end test against the real API with a free 1-hour sandbox key and the Humanless demo app.
Runs only with HUMANLESS_LIVE=1. Deletes the identity it creates."""

import os

import pytest
from humanless_agent_tools import TOOLS, HumanlessAgentClient
from humanless_agent_tools.testing import DemoAcme, sandbox_key_for_tests

pytestmark = [pytest.mark.live, pytest.mark.skipif(os.environ.get("HUMANLESS_LIVE") != "1", reason="set HUMANLESS_LIVE=1")]


def test_signup_verify_and_2fa_with_sandbox_key():
    client = HumanlessAgentClient(sandbox_key_for_tests())
    demo = DemoAcme()
    created = TOOLS["create_verification_identity"].run(client, {"channels": ["email", "totp"]})
    assert not created.is_error, created.text
    iid, email = created.data["identity_id"], created.data["email"]
    try:
        demo.signup(email)
        msg = TOOLS["wait_for_verification_code"].run(client, {"identity_id": iid, "timeout_seconds": 30})
        assert msg.data["status"] == "received", msg.text
        uri = demo.verify(email, msg.data["message"]["code"])

        enrolled = TOOLS["enroll_authenticator"].run(client, {"identity_id": iid, "otpauth_uri": uri})
        assert not enrolled.is_error, enrolled.text
        aid = enrolled.data["authenticator_id"]
        code = TOOLS["get_authenticator_code"].run(client, {"identity_id": iid, "authenticator_id": aid})
        assert not code.is_error, code.text
        assert demo.enable_2fa(email, code.data["code"])
    finally:
        deleted = TOOLS["delete_verification_identity"].run(client, {"identity_id": iid})
        assert not deleted.is_error, deleted.text
