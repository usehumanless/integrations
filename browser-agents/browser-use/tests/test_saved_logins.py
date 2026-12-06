"""Offline tests for saved logins (actions) and saved browser sessions (host-code helpers)."""

import json
from pathlib import Path

import httpx
import pytest
from browser_use import Tools

from humanless_browser_use import (
    ACTION_NAMES,
    SAVED_LOGIN_ACTION_NAMES,
    SAVED_LOGIN_DESCRIPTIONS,
    HumanlessActions,
    devtools_url,
)

SITE = "https://app.example.test"
ENC = "https%3A%2F%2Fapp.example.test"
STATE = {
    "cookies": [{"name": "sid", "value": "abc", "domain": "app.example.test", "path": "/", "expires": -1}],
    "origins": [{"origin": SITE, "localStorage": [{"name": "theme", "value": "dark"}]}],
}
SNAPSHOT = Path(__file__).with_name("mcp-saved-logins.json")


def test_saved_login_actions_are_opt_in_and_match_the_mcp_tools():
    assert sorted(t.name for t in HumanlessActions("hl_live_test").register(Tools()).functions) == sorted(ACTION_NAMES)
    tools = HumanlessActions("hl_live_test").register(Tools(), saved_logins=True)
    names = {t.name for t in tools.functions}
    assert names == set(ACTION_NAMES) | set(SAVED_LOGIN_ACTION_NAMES)
    mcp = {t["name"]: t for t in json.loads(SNAPSHOT.read_text())["tools"]}
    for t in tools.functions:
        if t.name not in SAVED_LOGIN_ACTION_NAMES:
            continue
        assert t.description == mcp[t.name]["description"] == SAVED_LOGIN_DESCRIPTIONS[t.name]
        for param, spec in t.function_schema.json_schema["properties"].items():
            assert spec.get("description") == mcp[t.name]["params"][param], (t.name, param)


class FakeApi:
    def __init__(self):
        self.calls = []
        self.logins = {}
        self.session = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        raw = request.url.raw_path.decode()
        self.calls.append((request.method, raw, body))
        if raw.startswith(f"/v1/identities/id1/logins/{ENC}"):
            if raw.endswith("/generate-password"):
                self.logins = {"username": body.get("username"), "password": "fake-generated-passw0rd!"}
                return httpx.Response(201, json={"origin": SITE, **self.logins, "has_password": True})
            if request.method == "PUT":
                self.logins.update(body)
                return httpx.Response(200, json={"origin": SITE, "username": self.logins.get("username"), "has_password": "password" in self.logins})
            if not self.logins:
                return httpx.Response(404, json={"error": {"code": "login_not_found", "message": "none"}})
            return httpx.Response(200, json={"origin": SITE, **self.logins})
        if raw == f"/v1/identities/id1/sessions/{ENC}":
            if request.method == "PUT":
                self.session = body["storage_state"]
                return httpx.Response(200, json={"origin": SITE, "cookie_count": len(self.session["cookies"])})
            if self.session is None:
                return httpx.Response(404, json={"error": {"code": "session_not_found", "message": "none"}})
            return httpx.Response(200, json={"origin": SITE, "storage_state": self.session})
        return httpx.Response(404, json={"error": {"code": "route_not_found", "message": raw}})


@pytest.fixture
def api(monkeypatch):
    fake = FakeApi()
    real = httpx.AsyncClient.__init__

    def patched(self, *a, **kw):
        kw["transport"] = httpx.MockTransport(fake)
        real(self, *a, **kw)

    monkeypatch.setattr(httpx.AsyncClient, "__init__", patched)
    return fake


async def test_save_login_generate_then_get_login(api):
    hl = HumanlessActions("hl_live_test", base_url="https://api.test")
    assert "error" in await hl.get_login("id1", SITE)
    gen = await hl.save_login("id1", SITE, username="a@x.test", generate_password=True)
    assert gen["password"] == "fake-generated-passw0rd!" and gen["username"] == "a@x.test"
    assert api.calls[-1][2] == {"username": "a@x.test"}
    assert await hl.get_login("id1", SITE) == {"origin": SITE, "username": "a@x.test", "password": "fake-generated-passw0rd!"}
    assert "error" in await hl.save_login("id1", SITE, password="x", generate_password=True)
    assert "error" in await hl.save_login("id1", SITE)
    saved = await hl.save_login("id1", SITE, password="Chosen-Passw0rd")
    assert saved == {"origin": SITE, "username": "a@x.test", "has_password": True}


class FakeContext:
    """Duck-typed Playwright (async API) BrowserContext."""

    def __init__(self):
        self.cookies, self.scripts = [], []

    async def storage_state(self):
        return STATE

    async def add_cookies(self, cookies):
        self.cookies.extend(cookies)

    async def add_init_script(self, script):
        self.scripts.append(script)


async def test_save_and_restore_session(api):
    hl = HumanlessActions("hl_live_test", base_url="https://api.test")
    assert await hl.restore_session("id1", SITE, FakeContext()) is False
    await hl.save_session("id1", SITE, FakeContext())
    assert api.session == STATE
    ctx = FakeContext()
    assert await hl.restore_session("id1", SITE, ctx) is True
    assert ctx.cookies == STATE["cookies"]
    assert len(ctx.scripts) == 1 and '"theme"' in ctx.scripts[0]


async def test_devtools_url(tmp_path):
    (tmp_path / "DevToolsActivePort").write_text("54321\n/devtools/browser/abc\n")
    assert await devtools_url(tmp_path) == "http://127.0.0.1:54321"
    with pytest.raises(TimeoutError):
        await devtools_url(tmp_path / "missing", timeout=0.1)
