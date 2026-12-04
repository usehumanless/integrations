import os
import re

import pytest
from crewai.tools import BaseTool
from humanless_agent_tools import TOOL_NAMES, TOOLS
from humanless_agent_tools.testing import DemoAcme, FakeHumanlessAPI, sandbox_key_for_tests
from crewai_humanless import (
    TOOL_CLASSES,
    HumanlessCreateIdentityTool,
    HumanlessUseBackupCodeTool,
    humanless_tools,
)


@pytest.fixture
def api():
    return FakeHumanlessAPI()


@pytest.fixture
def tools(api):
    return {t.name: t for t in humanless_tools(client=api.agent_client())}


def test_tools_are_crewai_base_tools(tools):
    assert list(tools) == TOOL_NAMES
    for name, t in tools.items():
        assert isinstance(t, BaseTool)
        assert t.description == TOOLS[name].description
        assert t.args_schema is TOOLS[name].args_schema
        assert [e.name for e in t.env_vars] == ["HUMANLESS_API_KEY", "HUMANLESS_BASE_URL"]
    assert len({id(t.client) for t in tools.values()}) == 1


def test_backup_code_tools_are_not_kept_across_turns(tools):
    assert tools["use_backup_code"].keep_across_turns is False
    assert tools["store_backup_codes"].keep_across_turns is False
    assert tools["get_totp_code"].keep_across_turns is True


def test_run_flow(api, tools):
    out = tools["create_verification_identity"].run(channels=["email", "totp"])
    iid = re.search(r"identity ([0-9a-f-]{36})", out).group(1)
    api.deliver(iid, url="https://app.test/login?t=abc")
    assert "Magic link: https://app.test/login?t=abc" in tools["wait_for_verification_code"].run(identity_id=iid, timeout_seconds=2)
    out = tools["enroll_authenticator"].run(identity_id=iid, otpauth_uri="otpauth://totp/Acme:me?secret=JBSWY3DPEHPK3PXP")
    aid = re.search(r"authenticator ([0-9a-f-]{36})", out).group(1)
    assert "Stored 1 backup codes" in tools["store_backup_codes"].run(identity_id=iid, authenticator_id=aid, codes=["x1"])
    assert "Backup code: x1" in tools["use_backup_code"].run(identity_id=iid, authenticator_id=aid)
    assert tools["use_backup_code"].run(identity_id=iid, authenticator_id=aid).startswith("Error 409 backup_codes_exhausted")


def test_crewai_validates_args(tools):
    with pytest.raises(ValueError):
        tools["create_verification_identity"].run(channels=["sms"])


async def test_arun(tools):
    assert await tools["list_identities"].arun() == "No identities found."


def test_structured_tool_conversion(tools):
    st = tools["get_totp_code"].to_structured_tool()
    assert st.name == "get_totp_code" and "identity_id" in st.args_schema.model_json_schema()["properties"]


def test_single_tool_from_env(monkeypatch):
    monkeypatch.setenv("HUMANLESS_API_KEY", "hl_env")
    t = HumanlessCreateIdentityTool()
    assert t.client.hl._api_key == "hl_env"
    assert "hl_secret" not in HumanlessCreateIdentityTool(api_key="hl_secret").model_dump_json()


def test_single_tool_with_client(api):
    t = HumanlessUseBackupCodeTool(client=api.sdk_client())
    assert t.run(identity_id="nope", authenticator_id="a").startswith("Error 404")
    assert set(TOOL_CLASSES) == set(TOOL_NAMES)


@pytest.mark.skipif(os.environ.get("HUMANLESS_LIVE") != "1", reason="set HUMANLESS_LIVE=1")
def test_live_sandbox():
    """Live: demo app sign-up, email code and 2FA through the CrewAI tools. Deletes its identity."""
    tools = {t.name: t for t in humanless_tools(sandbox_key_for_tests())}
    demo = DemoAcme()
    out = tools["create_verification_identity"].run(channels=["email"])
    iid = re.search(r"identity ([0-9a-f-]{36})", out).group(1)
    email = re.search(r"Email: (\S+)", out).group(1)
    try:
        demo.signup(email)
        msg = tools["wait_for_verification_code"].run(identity_id=iid, timeout_seconds=30)
        uri = demo.verify(email, re.search(r"OTP: (\d+)", msg).group(1))
        enrolled = tools["enroll_authenticator"].run(identity_id=iid, otpauth_uri=uri)
        aid = re.search(r"authenticator ([0-9a-f-]{36})", enrolled).group(1)
        code = tools["get_authenticator_code"].run(identity_id=iid, authenticator_id=aid)
        assert demo.enable_2fa(email, re.search(r": (\d{6,8}) \(valid", code).group(1))
    finally:
        assert tools["delete_verification_identity"].run(identity_id=iid).startswith("Deleted")
