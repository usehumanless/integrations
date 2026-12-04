import os

import pytest
from humanless_agent_tools import TOOL_NAMES, TOOLS
from humanless_agent_tools.testing import DemoAcme, FakeHumanlessAPI, sandbox_key_for_tests
from llama_index.core.tools import FunctionTool
from llama_index.core.tools.tool_spec.base import BaseToolSpec
from llama_index.tools.humanless import HumanlessToolSpec


@pytest.fixture
def api():
    return FakeHumanlessAPI()


@pytest.fixture
def tools(api):
    return {t.metadata.name: t for t in HumanlessToolSpec(client=api.sdk_client()).to_tool_list()}


def test_class():
    names_of_base_classes = [b.__name__ for b in HumanlessToolSpec.__mro__]
    assert BaseToolSpec.__name__ in names_of_base_classes


def test_spec_functions_and_descriptions(tools):
    assert list(tools) == TOOL_NAMES
    for name, t in tools.items():
        assert isinstance(t, FunctionTool)
        assert TOOLS[name].description in t.metadata.description


def test_schemas_carry_param_descriptions_and_hide_sms(tools):
    params = tools["create_verification_identity"].metadata.get_parameters_dict()
    assert params["properties"]["channels"]["description"].startswith("Which channels")
    assert "sms" not in str(params).lower()
    wait = tools["wait_for_verification_code"].metadata.get_parameters_dict()
    assert wait["required"] == ["identity_id"]
    assert set(wait["properties"]["channel"]["enum"]) == {"any", "email"}


def test_flow(api, tools):
    out = tools["create_verification_identity"].call(channels=["email", "totp"])
    assert not out.is_error
    iid = next(i for i in api.identities)
    assert iid in out.content
    api.deliver(iid, code="246810")
    assert "OTP: 246810" in tools["wait_for_verification_code"].call(identity_id=iid, timeout_seconds=2).content
    assert "TOTP code: 111111" in tools["get_totp_code"].call(identity_id=iid).content
    out = tools["enroll_authenticator"].call(identity_id=iid, secret="JBSWY3DPEHPK3PXP", issuer="GitHub")
    assert "Current code: 654321" in out.content
    assert "Code for GitHub" in tools["get_authenticator_code"].call(identity_id=iid, issuer="GitHub").content
    assert f"Deleted identity {iid}." == tools["delete_verification_identity"].call(identity_id=iid).content


def test_errors_are_returned_as_text(tools):
    assert tools["get_totp_code"].call(identity_id="missing").content.startswith("Error 404 identity_not_found")
    assert "exactly one" in tools["enroll_authenticator"].call(identity_id="x").content


async def test_acall(api, tools):
    out = await tools["list_identities"].acall()
    assert out.content == "No identities found."


def test_include_exclude(api):
    spec = HumanlessToolSpec(client=api.sdk_client(), include=["get_totp_code", "list_identities"])
    assert [t.metadata.name for t in spec.to_tool_list()] == ["get_totp_code", "list_identities"]
    spec = HumanlessToolSpec(client=api.sdk_client(), exclude=["revoke_authenticator"])
    assert "revoke_authenticator" not in [t.metadata.name for t in spec.to_tool_list()]
    assert len(HumanlessToolSpec.spec_functions) == 11  # class attribute untouched


def test_env_key(monkeypatch):
    monkeypatch.setenv("HUMANLESS_API_KEY", "hl_env")
    assert HumanlessToolSpec().client.hl._api_key == "hl_env"


@pytest.mark.skipif(os.environ.get("HUMANLESS_LIVE") != "1", reason="set HUMANLESS_LIVE=1")
def test_live_sandbox():
    """Live: demo app sign-up, email code and 2FA through the LlamaIndex tools. Deletes its identity."""
    import re

    tools = {t.metadata.name: t for t in HumanlessToolSpec(sandbox_key_for_tests()).to_tool_list()}
    demo = DemoAcme()
    out = tools["create_verification_identity"].call(channels=["email"]).content
    iid = re.search(r"identity ([0-9a-f-]{36})", out).group(1)
    email = re.search(r"Email: (\S+)", out).group(1)
    try:
        demo.signup(email)
        msg = tools["wait_for_verification_code"].call(identity_id=iid, timeout_seconds=30).content
        uri = demo.verify(email, re.search(r"OTP: (\d+)", msg).group(1))
        enrolled = tools["enroll_authenticator"].call(identity_id=iid, otpauth_uri=uri).content
        aid = re.search(r"authenticator ([0-9a-f-]{36})", enrolled).group(1)
        code = tools["get_authenticator_code"].call(identity_id=iid, authenticator_id=aid).content
        assert demo.enable_2fa(email, re.search(r": (\d{6,8}) \(valid", code).group(1))
    finally:
        assert tools["delete_verification_identity"].call(identity_id=iid).content.startswith("Deleted")
