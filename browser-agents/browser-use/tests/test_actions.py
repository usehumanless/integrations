"""Offline tests: the actions register on a real browser-use Tools and call the Humanless REST API correctly."""

import json
from pathlib import Path

import httpx
import pytest
from browser_use import Tools

from humanless_browser_use import ACTION_NAMES, DESCRIPTIONS, HumanlessActions, create_sandbox_key



def test_registers_every_action_on_browser_use_tools():
    tools = HumanlessActions("hl_live_test").register(Tools())
    assert sorted(t.name for t in tools.functions) == sorted(ACTION_NAMES)
    by_name = {t.name: t for t in tools.functions}
    assert "otpauth" in by_name["enroll_authenticator"].description
    # the JSON schema the model sees comes from the function signature
    params = by_name["wait_for_verification_code"].function_schema.json_schema
    assert params["required"] == ["identity_id"]
    assert set(params["properties"]) == {"identity_id", "channel", "timeout_seconds", "since_unix_ms"}
    assert params["properties"]["identity_id"]["description"] == "identity_id returned by create_verification_identity."
    create = by_name["create_verification_identity"].function_schema.json_schema
    assert "declared_platforms" in create["properties"]


MCP_SNAPSHOT = Path(__file__).resolve().parents[3] / "mcp-tools.json"


@pytest.mark.skipif(not MCP_SNAPSHOT.exists(), reason="mcp-tools.json snapshot lives at the repo root")
def test_names_and_descriptions_match_the_mcp_server():
    mcp = {t["name"]: t for t in json.loads(MCP_SNAPSHOT.read_text())["tools"]}
    tools = HumanlessActions("hl_live_test").register(Tools())
    for t in tools.functions:
        assert t.name in mcp, t.name
        assert t.description == mcp[t.name]["description"], t.name
        assert DESCRIPTIONS[t.name] == mcp[t.name]["description"]
        props = t.function_schema.json_schema["properties"]
        for param, spec in props.items():
            assert spec.get("description") == mcp[t.name]["params"][param], (t.name, param)


def test_requires_a_key(monkeypatch):
    monkeypatch.delenv("HUMANLESS_API_KEY", raising=False)
    with pytest.raises(ValueError):
        HumanlessActions()


class FakeApi:
    def __init__(self):
        self.calls = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append((request.method, request.url.path, request.content and json.loads(request.content)))
        assert request.headers["authorization"] == "Bearer hl_live_test"
        p = request.url.path
        if request.method == "POST" and p == "/v1/identities":
            if json.loads(request.content)["channels"] == ["sms"]:
                return httpx.Response(200, json={"identity_id": "id2", "phone": "+15555550100", "expires_at": "t"})
            return httpx.Response(200, json={"identity_id": "id1", "email": "a@x.test", "expires_at": "t"})
        if p == "/v1/identities/id1/totp":
            return httpx.Response(200, json={"code": "333333", "seconds_remaining": 12})
        if p == "/v1/identities/id1/wait":
            return httpx.Response(200, json={"type": "otp", "code": "123456", "url": "https://x.test/l", "channel": "email",
                                             "sender": "demo@x", "subject": "Code", "received_at": "2026-01-01T00:00:00Z",
                                             "raw_snippet": ""})
        if request.method == "POST" and p == "/v1/identities/id1/authenticators":
            return httpx.Response(200, json={"authenticator_id": "au1", "current_code": "654321", "seconds_remaining": 20,
                                             "warning": "w"})
        if p == "/v1/identities/id1/authenticators/au1/code":
            return httpx.Response(200, json={"authenticator_id": "au1", "code": "111111", "seconds_remaining": 5,
                                             "next_code": "222222"})
        if request.method == "DELETE" and p == "/v1/identities/id1":
            return httpx.Response(200, json={"identity_id": "id1", "status": "deleted"})
        return httpx.Response(404, json={"error": {"code": "not_found", "message": p}})


@pytest.fixture
def api(monkeypatch):
    fake = FakeApi()
    real = httpx.AsyncClient.__init__

    def patched(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(fake)
        real(self, *a, **kw)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", patched)
    return fake


async def test_full_flow_against_mock_api(api):
    hl = HumanlessActions("hl_live_test", base_url="https://api.test/v1")
    idn = await hl.create_verification_identity(declared_platforms=["google"])
    assert idn["email"] == "a@x.test" and hl.created == ["id1"]
    assert api.calls[0][2] == {"channels": ["email"], "ttl_seconds": 3600, "declared_platforms": ["google"]}
    got = await hl.wait_for_verification_code("id1")
    assert got["status"] == "received" and got["code"] == "123456" and got["url"] == "https://x.test/l"
    enrolled = await hl.enroll_authenticator("id1", otpauth_uri="otpauth://totp/A:b?secret=JBSWY3DPEHPK3PXP")
    assert enrolled == {"authenticator_id": "au1", "code": "654321", "seconds_remaining": 20, "warning": "w"}
    assert (await hl.get_authenticator_code("id1", "au1"))["next_code"] == "222222"
    await hl.cleanup()
    assert hl.created == []
    assert any(m == "DELETE" and path == "/v1/identities/id1" for m, path, _ in api.calls)


async def test_sms_channel_is_passed_through(api):
    # SMS is live on the API (was "coming soon"): the action must not block it client-side.
    hl = HumanlessActions("hl_live_test", base_url="https://api.test")
    idn = await hl.create_verification_identity(["sms"])
    assert idn["phone"] == "+15555550100"
    assert api.calls[0][2]["channels"] == ["sms"]
    assert "error" in await hl.create_verification_identity(["fax"])


async def test_get_authenticator_code_without_id_or_issuer_auto_picks(api):
    # examples/login_2fa.py calls it with only identity_id: the API picks the identity's single authenticator.
    hl = HumanlessActions("hl_live_test", base_url="https://api.test")
    got = await hl.get_authenticator_code("id1")
    assert got == {"code": "333333", "seconds_remaining": 12}
    assert api.calls[-1][:2] == ("GET", "/v1/identities/id1/totp")


async def test_create_sandbox_key_is_tagged(monkeypatch):
    seen = {}

    def fake(request: httpx.Request) -> httpx.Response:
        seen["path"], seen["body"] = request.url.path, json.loads(request.content)
        return httpx.Response(200, json={"key": "hl_live_sbx"})

    real = httpx.AsyncClient.__init__

    def patched(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(fake)
        real(self, *a, **kw)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", patched)
    assert (await create_sandbox_key("https://api.test/v1"))["key"] == "hl_live_sbx"
    assert seen == {"path": "/v1/sandbox/keys", "body": {"utm_source": "humanless-browser-use", "utm_medium": "package"}}


async def test_enroll_needs_exactly_one_source():
    hl = HumanlessActions("hl_live_test")
    assert "error" in await hl.enroll_authenticator("id1")
    assert "error" in await hl.enroll_authenticator("id1", otpauth_uri="otpauth://x", secret="ABC")
