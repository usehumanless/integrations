import pytest
from humanless_agent_tools import TOOL_NAMES, TOOLS, HumanlessAgentClient, mint_sandbox_key, select_tools
from humanless_agent_tools.testing import FakeHumanlessAPI

import httpx


@pytest.fixture
def api():
    return FakeHumanlessAPI()


@pytest.fixture
def client(api):
    return api.agent_client()


def run(client, name, **args):
    return TOOLS[name].run(client, args)


def test_registry_mirrors_mcp_tool_names():
    assert TOOL_NAMES == [
        "create_verification_identity",
        "wait_for_verification_code",
        "get_totp_code",
        "enroll_authenticator",
        "list_authenticators",
        "get_authenticator_code",
        "store_backup_codes",
        "use_backup_code",
        "revoke_authenticator",
        "delete_verification_identity",
        "list_identities",
    ]
    for t in TOOLS.values():
        assert t.description and t.args_schema.model_json_schema()["type"] == "object"


def test_sms_is_not_exposed():
    for t in TOOLS.values():
        assert "sms" not in str(t.args_schema.model_json_schema()).lower()
    r = TOOLS["create_verification_identity"].run(None, {"channels": ["sms"]})  # type: ignore[arg-type]
    assert r.is_error and "Invalid arguments" in r.text


def test_email_flow(api, client):
    r = run(client, "create_verification_identity", channels=["email"])
    assert not r.is_error
    iid = r.data["identity_id"]
    assert f"Email: {r.data['email']}" in r.text and iid in r.text
    api.deliver(iid, code="482913")
    r = run(client, "wait_for_verification_code", identity_id=iid, timeout_seconds=2)
    assert r.data["status"] == "received" and "OTP: 482913" in r.text
    api.deliver(iid, url="https://app.test/magic?t=1")
    r = run(client, "wait_for_verification_code", identity_id=iid, timeout_seconds=2)
    assert "Magic link: https://app.test/magic?t=1" in r.text
    r = run(client, "delete_verification_identity", identity_id=iid)
    assert r.text == f"Deleted identity {iid}."


def test_wait_timeout_is_not_an_error(client):
    iid = run(client, "create_verification_identity").data["identity_id"]
    r = run(client, "wait_for_verification_code", identity_id=iid, timeout_seconds=0.2)
    assert not r.is_error and r.data["status"] == "timeout" and "call wait_for_verification_code again" in r.text


def test_wait_passes_since(api, client):
    import time

    iid = run(client, "create_verification_identity").data["identity_id"]
    api.deliver(iid, code="1")
    future = int(time.time() * 1000) + 60_000
    r = run(client, "wait_for_verification_code", identity_id=iid, timeout_seconds=0.2, since_unix_ms=future)
    assert r.data["status"] == "timeout"  # the message is older than `since`, so the API skipped it
    r = run(client, "wait_for_verification_code", identity_id=iid, timeout_seconds=1, since_unix_ms=0)
    assert "OTP: 1" in r.text


def test_totp_and_authenticators(client):
    iid = run(client, "create_verification_identity", channels=["email", "totp"]).data["identity_id"]
    assert "TOTP code: 111111" in run(client, "get_totp_code", identity_id=iid).text

    r = run(client, "enroll_authenticator", identity_id=iid, otpauth_uri="otpauth://totp/Acme:me@x.test?secret=JBSWY3DPEHPK3PXP&issuer=Acme")
    assert not r.is_error, r.text
    aid = r.data["authenticator_id"]
    assert "Current code: 654321" in r.text and "(Acme: me@x.test)" in r.text and "WARNING" in r.text

    assert aid in run(client, "list_authenticators", identity_id=iid).text
    assert "Code for Acme: 654321" in run(client, "get_authenticator_code", identity_id=iid, authenticator_id=aid).text
    assert "Code for Acme" in run(client, "get_authenticator_code", identity_id=iid, issuer="acme").text
    assert "TOTP code for Acme" in run(client, "get_totp_code", identity_id=iid, issuer="Acme").text

    r = run(client, "store_backup_codes", identity_id=iid, authenticator_id=aid, codes=["aaaa-1111", "bbbb-2222"])
    assert r.text == f"Stored 2 backup codes for authenticator {aid}."
    assert "Backup code: aaaa-1111 (1 unused" in run(client, "use_backup_code", identity_id=iid, authenticator_id=aid).text
    run(client, "use_backup_code", identity_id=iid, authenticator_id=aid)
    r = run(client, "use_backup_code", identity_id=iid, authenticator_id=aid)
    assert r.is_error and r.text.startswith("Error 409 backup_codes_exhausted") and r.data["error"]["code"] == "backup_codes_exhausted"

    assert "is revoked" in run(client, "revoke_authenticator", identity_id=iid, authenticator_id=aid).text
    assert "No authenticators" in run(client, "list_authenticators", identity_id=iid).text


def test_enroll_requires_exactly_one_source(client):
    r = run(client, "enroll_authenticator", identity_id="x")
    assert r.is_error and "exactly one" in r.text
    r = run(client, "enroll_authenticator", identity_id="x", secret="AAAA", otpauth_uri="otpauth://totp/a")
    assert r.is_error


def test_enroll_by_secret_and_qr_send_api_fields(api, client):
    iid = run(client, "create_verification_identity").data["identity_id"]
    run(client, "enroll_authenticator", identity_id=iid, secret="jbsw y3dp", issuer="GitHub", digits=8, algorithm="SHA256", period=60)
    run(client, "enroll_authenticator", identity_id=iid, qr_image_base64="data:image/png;base64,AAAA")
    posts = [b for (m, p, b) in api.requests if m == "POST" and p.endswith("/authenticators")]
    assert posts[0] == {"secret": "jbsw y3dp", "issuer": "GitHub", "digits": 8, "algorithm": "SHA256", "period": 60}
    assert posts[1] == {"qr_image": "data:image/png;base64,AAAA"}


def test_api_errors_become_results(client):
    r = run(client, "get_totp_code", identity_id="nope")
    assert r.is_error and r.text.startswith("Error 404 identity_not_found")


def test_list_identities(client):
    for _ in range(3):
        run(client, "create_verification_identity")
    r = run(client, "list_identities", limit=2)
    assert len(r.data["identities"]) == 2 and 'cursor "c2"' in r.text


def test_select_tools():
    assert [t.name for t in select_tools(include=["get_totp_code"])] == ["get_totp_code"]
    assert "delete_verification_identity" not in [t.name for t in select_tools(exclude=["delete_verification_identity"])]
    with pytest.raises(ValueError):
        select_tools(include=["send_sms"])


def test_client_reads_env(monkeypatch):
    monkeypatch.setenv("HUMANLESS_API_KEY", "hl_env")
    assert HumanlessAgentClient().hl._api_key == "hl_env"


def test_mint_sandbox_key_mocked():
    def handler(req):
        assert req.method == "POST" and req.url.path == "/v1/sandbox/keys"
        assert "authorization" not in req.headers
        return httpx.Response(201, json={"key": "hl_live_sbx", "sandbox": True})

    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        assert mint_sandbox_key(base_url="https://api.test", http_client=http)["key"] == "hl_live_sbx"


def test_mint_sandbox_key_error():
    def handler(req):
        return httpx.Response(429, json={"error": {"code": "rate_limited", "message": "slow down"}})

    from humanless import HumanlessError

    with httpx.Client(transport=httpx.MockTransport(handler)) as http, pytest.raises(HumanlessError) as e:
        mint_sandbox_key(base_url="https://api.test", http_client=http)
    assert e.value.code == "rate_limited"


def test_create_passes_declared_platforms(api, client):
    r = run(client, "create_verification_identity", channels=["email"], declared_platforms=["google"])
    assert not r.is_error
    method, path, body = api.requests[-1]
    assert (method, path) == ("POST", "/v1/identities")
    assert body["declared_platforms"] == ["google"]
    assert r.data["declared_platforms"] == ["google"]


def test_create_without_declared_platforms_omits_it(api, client):
    run(client, "create_verification_identity", channels=["email"])
    assert "declared_platforms" not in (api.requests[-1][2] or {})


def test_declared_platforms_limits(client):
    r = run(client, "create_verification_identity", declared_platforms=["a"] * 6)
    assert r.is_error and "declared_platforms" in r.text


def test_enroll_algorithm_any_case(api, client):
    idn = run(client, "create_verification_identity").data
    r = run(client, "enroll_authenticator", identity_id=idn["identity_id"], secret="JBSWY3DPEHPK3PXP", algorithm="sha-256")
    assert not r.is_error, r.text
    assert api.requests[-1][2]["algorithm"] == "SHA256"


def test_demo_acme_enable_2fa_reads_current_done_page():
    # the demo's success page copy changed ("You're all set" -> "Your agent just cleared email + 2FA") and
    # enable_2fa reported a failed 2FA on a passing flow; it keys on the stable alert line instead
    from humanless_agent_tools.testing import DemoAcme

    done = ("<h1>Your agent just cleared email + 2FA</h1><div class=\"alert ok\">Account created, email verified "
            "and two-factor authentication turned on.</div>")
    pages = {"/demo/acme/2fa": done}
    transport = httpx.MockTransport(lambda req: httpx.Response(200, text=pages.get(req.url.path, "<p>Wrong code</p>")))
    assert DemoAcme("https://api.test", httpx.Client(transport=transport)).enable_2fa("a@b.c", "123456") is True
    pages.clear()
    assert DemoAcme("https://api.test", httpx.Client(transport=transport)).enable_2fa("a@b.c", "000000") is False
