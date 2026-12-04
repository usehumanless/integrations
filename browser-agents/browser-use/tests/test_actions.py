"""Offline tests: the actions register on a real browser-use Tools and call the Humanless REST API correctly."""

import json

import httpx
import pytest
from browser_use import Tools

from humanless_browser_use import ACTION_NAMES, HumanlessActions



def test_registers_every_action_on_browser_use_tools():
    tools = HumanlessActions("hl_live_test").register(Tools())
    assert sorted(t.name for t in tools.functions) == sorted(ACTION_NAMES)
    by_name = {t.name: t for t in tools.functions}
    assert "otpauth" in by_name["enroll_authenticator"].description
    # the JSON schema the model sees comes from the function signature
    params = by_name["wait_for_email_code"].function_schema.json_schema
    assert params["required"] == ["identity_id"]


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
            return httpx.Response(200, json={"identity_id": "id1", "email": "a@x.test", "expires_at": "t"})
        if p == "/v1/identities/id1/wait":
            return httpx.Response(200, json={"type": "otp", "code": "123456", "url": None, "channel": "email",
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
    inbox = await hl.create_inbox()
    assert inbox["email"] == "a@x.test" and hl.created == ["id1"]
    assert (await hl.wait_for_email_code("id1"))["code"] == "123456"
    enrolled = await hl.enroll_authenticator("id1", otpauth_uri="otpauth://totp/A:b?secret=JBSWY3DPEHPK3PXP")
    assert enrolled == {"authenticator_id": "au1", "code": "654321", "seconds_remaining": 20, "warning": "w"}
    assert (await hl.get_authenticator_code("id1", "au1"))["next_code"] == "222222"
    await hl.cleanup()
    assert hl.created == []
    assert any(m == "DELETE" and path == "/v1/identities/id1" for m, path, _ in api.calls)


async def test_enroll_needs_exactly_one_source():
    hl = HumanlessActions("hl_live_test")
    assert "error" in await hl.enroll_authenticator("id1")
    assert "error" in await hl.enroll_authenticator("id1", otpauth_uri="otpauth://x", secret="ABC")
