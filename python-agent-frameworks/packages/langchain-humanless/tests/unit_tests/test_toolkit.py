import pytest
from humanless_agent_tools import TOOL_NAMES
from humanless_agent_tools.testing import FakeHumanlessAPI
from langchain_core.messages import ToolMessage
from langchain_core.tools import BaseToolkit
from langchain_humanless import HumanlessToolkit


@pytest.fixture
def api():
    return FakeHumanlessAPI()


def call(tool, **args):
    return tool.invoke({"name": tool.name, "args": args, "id": "call_1", "type": "tool_call"})


def test_toolkit_is_a_base_toolkit_with_all_tools(api):
    tk = HumanlessToolkit(client=api.sdk_client())
    assert isinstance(tk, BaseToolkit)
    tools = tk.get_tools()
    assert [t.name for t in tools] == TOOL_NAMES
    assert len({id(t.api_wrapper) for t in tools}) == 1  # one shared client


def test_include_exclude(api):
    tk = HumanlessToolkit(client=api.sdk_client(), include=["create_verification_identity", "get_totp_code"])
    assert [t.name for t in tk.get_tools()] == ["create_verification_identity", "get_totp_code"]
    tk = HumanlessToolkit(client=api.sdk_client(), exclude=["delete_verification_identity"])
    assert "delete_verification_identity" not in [t.name for t in tk.get_tools()]


def test_api_key_param(monkeypatch):
    monkeypatch.delenv("HUMANLESS_API_KEY", raising=False)
    tools = HumanlessToolkit(api_key="hl_param", base_url="https://api.test").get_tools()
    hl = tools[0].api_wrapper.hl
    assert hl._api_key == "hl_param" and hl.base_url == "https://api.test"
    assert "hl_param" not in repr(HumanlessToolkit(api_key="hl_param"))  # SecretStr


def test_content_and_artifact_flow(api):
    tools = {t.name: t for t in HumanlessToolkit(client=api.sdk_client()).get_tools()}
    msg = call(tools["create_verification_identity"], channels=["email"])
    assert isinstance(msg, ToolMessage) and msg.status == "success"
    iid = msg.artifact["identity_id"]
    assert msg.artifact["email"] in msg.content
    api.deliver(iid, code="777123")
    msg = call(tools["wait_for_verification_code"], identity_id=iid, timeout_seconds=2)
    assert "OTP: 777123" in msg.content and msg.artifact["message"]["code"] == "777123"


def test_api_error_becomes_error_tool_message(api):
    tools = {t.name: t for t in HumanlessToolkit(client=api.sdk_client()).get_tools()}
    msg = call(tools["get_totp_code"], identity_id="missing")
    assert msg.status == "error" and "Error 404 identity_not_found" in msg.content


def test_schema_validation_rejects_sms(api):
    tool = HumanlessToolkit(client=api.sdk_client()).get_tools()[0]
    with pytest.raises(Exception):
        tool.invoke({"channels": ["sms"]})


def test_tool_call_schema_has_no_client_field(api):
    for t in HumanlessToolkit(client=api.sdk_client()).get_tools():
        props = t.tool_call_schema.model_json_schema().get("properties", {})
        assert "api_wrapper" not in props


async def test_ainvoke(api):
    tools = {t.name: t for t in HumanlessToolkit(client=api.sdk_client()).get_tools()}
    msg = await tools["list_identities"].ainvoke({"name": "list_identities", "args": {}, "id": "1", "type": "tool_call"})
    assert msg.content == "No identities found."


def test_bind_tools_format():
    from langchain_core.utils.function_calling import convert_to_openai_tool

    from langchain_humanless import HumanlessEnrollAuthenticatorTool

    spec = convert_to_openai_tool(HumanlessEnrollAuthenticatorTool(api_wrapper=FakeHumanlessAPI().agent_client()))
    assert spec["function"]["name"] == "enroll_authenticator"
    assert {"otpauth_uri", "secret", "qr_image_base64"} <= set(spec["function"]["parameters"]["properties"])
