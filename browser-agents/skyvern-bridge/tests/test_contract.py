"""The bridge against Skyvern's exact totp_url request/response contract, with Humanless mocked.

`skyvern_post` reproduces what skyvern 1.0.58 sends (skyvern/services/otp_service.py `_get_otp_value_from_url` +
skyvern/forge/sdk/core/security.py `generate_skyvern_webhook_signature`), and `skyvern_reads` what it accepts.
"""

import hashlib
import hmac
import json
import time

import httpx
import pytest
from starlette.testclient import TestClient

from humanless_skyvern_bridge import BridgeConfig, create_app

SKYVERN_KEY = "sk_test_skyvern"


def skyvern_post(client: TestClient, path: str, payload: dict, api_key: str = SKYVERN_KEY, ts: int | None = None):
    body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    sig = hmac.new(api_key.encode(), msg=body.encode(), digestmod=hashlib.sha256).hexdigest()
    headers = {"x-skyvern-timestamp": str(ts or int(time.time())), "x-skyvern-signature": sig, "Content-Type": "application/json"}
    return client.post(path, content=body, headers=headers)


def skyvern_reads(res: httpx.Response):
    """Skyvern's acceptance: 200 + JSON object; the code is body['verification_code'] when truthy, else poll again."""
    if res.status_code != 200:
        return None
    body = res.json()
    assert isinstance(body, dict)
    return body.get("verification_code") or None


class FakeHumanless:
    def __init__(self):
        self.messages: list[dict] = []
        self.totp = [{"code": "222222", "seconds_remaining": 2}, {"code": "333333", "seconds_remaining": 30}]
        self.calls: list[str] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.calls.append(f"{req.method} {req.url.path}")
        assert req.headers["authorization"] == "Bearer hl_live_test"
        if req.url.path == "/v1/identities/id1/wait":
            if self.messages:
                return httpx.Response(200, json=self.messages.pop(0))
            return httpx.Response(408, json={"error": {"code": "timeout", "message": "no message"}})
        if req.url.path == "/v1/identities/id1/authenticators/au1/code":
            return httpx.Response(200, json={"authenticator_id": "au1", **self.totp.pop(0)})
        return httpx.Response(404, json={"error": {"code": "not_found", "message": "nope"}})


def msg(code=None, url=None):
    return {"type": "otp" if code else "magic_link", "code": code, "url": url, "channel": "email", "sender": "s",
            "subject": None, "received_at": "2026-12-04T00:00:00.000Z", "raw_snippet": ""}


@pytest.fixture
def fake():
    return FakeHumanless()


@pytest.fixture
def client(fake):
    cfg = BridgeConfig(humanless_api_key="hl_live_test", skyvern_api_key=SKYVERN_KEY, humanless_base_url="https://api.test",
                       wait_seconds=0.3, transport=httpx.MockTransport(fake))
    return TestClient(create_app(cfg))


def test_email_code_is_served_in_skyverns_shape(client, fake):
    fake.messages.append(msg(code="123456"))
    res = skyvern_post(client, "/skyvern/totp/email/id1", {"task_id": "tsk_1"})
    assert res.json() == {"verification_code": "123456"}
    assert skyvern_reads(res) == "123456"


def test_no_message_yet_keeps_skyvern_polling(client):
    res = skyvern_post(client, "/skyvern/totp/email/id1", {"workflow_run_id": "wr_1", "workflow_permanent_id": "wpid_1"})
    assert res.status_code == 200
    assert skyvern_reads(res) is None


def test_magic_link_kind(client, fake):
    fake.messages.append(msg(url="https://app.test/verify?t=abc"))
    res = skyvern_post(client, "/skyvern/totp/email/id1?kind=link", {"task_id": "tsk_1"})
    assert skyvern_reads(res) == "https://app.test/verify?t=abc"


def test_any_kind_prefers_code(client, fake):
    fake.messages.append(msg(code="999999", url="https://app.test/x"))
    assert skyvern_reads(skyvern_post(client, "/skyvern/totp/email/id1?kind=any", {"task_id": "t"})) == "999999"


def test_authenticator_code_waits_out_an_expiring_period(client, fake):
    started = time.monotonic()
    res = skyvern_post(client, "/skyvern/totp/authenticator/id1/au1", {"task_id": "tsk_1"})
    assert skyvern_reads(res) == "333333"  # the first code had 2 s left: the bridge waited for the next one
    assert time.monotonic() - started >= 2


def test_humanless_errors_do_not_break_skyverns_poll(client):
    res = skyvern_post(client, "/skyvern/totp/authenticator/id1/missing", {"task_id": "t"})
    assert res.status_code == 200 and skyvern_reads(res) is None
    assert "not_found" in res.json()["detail"]


@pytest.mark.parametrize(
    "mutate, reason",
    [
        (lambda c: skyvern_post(c, "/skyvern/totp/email/id1", {"task_id": "t"}, api_key="wrong"), "bad x-skyvern-signature"),
        (lambda c: skyvern_post(c, "/skyvern/totp/email/id1", {"task_id": "t"}, ts=int(time.time()) - 3600), "stale"),
        (lambda c: c.post("/skyvern/totp/email/id1", json={"task_id": "t"}), "missing"),
    ],
)
def test_rejects_requests_not_signed_by_skyvern(client, fake, mutate, reason):
    res = mutate(client)
    assert res.status_code == 401 and reason in res.json()["error"]
    assert fake.calls == []  # Humanless never touched


def test_identity_allowlist(fake):
    cfg = BridgeConfig(humanless_api_key="hl_live_test", skyvern_api_key=SKYVERN_KEY, humanless_base_url="https://api.test",
                       wait_seconds=0.3, transport=httpx.MockTransport(fake), allowed_identity_ids={"other"})
    res = skyvern_post(TestClient(create_app(cfg)), "/skyvern/totp/email/id1", {"task_id": "t"})
    assert res.status_code == 403 and fake.calls == []


def test_from_env_requires_signature_key(monkeypatch):
    monkeypatch.setenv("HUMANLESS_API_KEY", "hl_live_test")
    monkeypatch.delenv("SKYVERN_API_KEY", raising=False)
    monkeypatch.delenv("BRIDGE_ALLOW_UNSIGNED", raising=False)
    with pytest.raises(SystemExit):
        BridgeConfig.from_env()
    monkeypatch.setenv("BRIDGE_WAIT_SECONDS", "99")
    monkeypatch.setenv("SKYVERN_API_KEY", "sk")
    assert BridgeConfig.from_env().wait_seconds == 25.0  # capped under Skyvern's 30 s request timeout
