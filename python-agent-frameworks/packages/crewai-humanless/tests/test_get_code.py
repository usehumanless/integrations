import re

import pytest
from crewai.tools import BaseTool
from humanless_agent_tools.testing import FakeHumanlessAPI
from crewai_humanless import HumanlessGetCodeTool, humanless_tools


@pytest.fixture
def api():
    return FakeHumanlessAPI()


@pytest.fixture
def ident(api):
    tools = {t.name: t for t in humanless_tools(client=api.agent_client())}
    out = tools["create_verification_identity"].run(channels=["email", "totp"])
    return re.search(r"identity ([0-9a-f-]{36})", out).group(1)


@pytest.fixture
def tool(api):
    return HumanlessGetCodeTool(client=api.agent_client())


def test_is_crewai_tool(tool):
    assert isinstance(tool, BaseTool) and tool.name == "humanless_get_code"
    props = tool.to_structured_tool().args_schema.model_json_schema()["properties"]
    assert props["channel"]["enum"] == ["any", "email", "sms", "totp"]


def test_email_code(api, tool, ident):
    api.deliver(ident, code="482913")
    out = tool.run(identity_id=ident, channel="email", timeout_seconds=2)
    assert "OTP: 482913" in out and "via email" in out


def test_magic_link_default_channel(api, tool, ident):
    api.deliver(ident, url="https://app.test/login?t=abc")
    assert "Magic link: https://app.test/login?t=abc" in tool.run(identity_id=ident, timeout_seconds=2)


def test_sms_code_passes_channel(api, tool, ident, monkeypatch):
    msg = api.deliver(ident, code="771204")
    msg["channel"] = "sms"
    seen = {}
    real = tool.client.wait_for_message

    def spy(iid, **kw):
        seen.update(kw)
        return real(iid, **kw)

    monkeypatch.setattr(tool.client, "wait_for_message", spy)
    out = tool.run(identity_id=ident, channel="sms", timeout_seconds=2)
    assert seen["channel"] == "sms" and "OTP: 771204" in out and "via sms" in out


def test_totp_one_call(api, tool, ident):
    n = len(api.requests)
    out = tool.run(identity_id=ident, channel="totp")
    assert out.startswith("TOTP code: 111111")
    assert [(m, p) for m, p, _ in api.requests[n:]] == [("GET", f"/v1/identities/{ident}/totp")]


def test_totp_imported_authenticator_by_issuer(api, tool, ident):
    tools = {t.name: t for t in humanless_tools(client=api.agent_client())}
    tools["enroll_authenticator"].run(identity_id=ident, otpauth_uri="otpauth://totp/Acme:me?secret=JBSWY3DPEHPK3PXP&issuer=Acme")
    out = tool.run(identity_id=ident, channel="totp", issuer="Acme")
    assert re.match(r"TOTP code for Acme: \d{6}", out)


def test_timeout_is_readable(tool, ident):
    out = tool.run(identity_id=ident, channel="email", timeout_seconds=0.5)
    assert out.startswith("No email message arrived within 0.5 seconds")


def test_api_error_is_text(tool):
    assert tool.run(identity_id="nope", channel="totp").startswith("Error 404 identity_not_found")


def test_rejects_unknown_channel(tool, ident):
    with pytest.raises(Exception):
        tool.run(identity_id=ident, channel="voice")


def test_not_in_default_toolset(api):
    assert "humanless_get_code" not in {t.name for t in humanless_tools(client=api.agent_client())}


def test_version_matches_pyproject():
    import pathlib, re
    import crewai_humanless

    text = (pathlib.Path(__file__).resolve().parents[1] / "pyproject.toml").read_text()
    assert re.search(r'^version = "([^"]+)"', text, re.M).group(1) == crewai_humanless.__version__
