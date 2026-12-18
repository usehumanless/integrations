"""HumanlessMCP offline: tools/list -> browser-use actions, calls, errors and cleanup (MCP session faked)."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic_ai import ModelRetry

from browser_use import Tools
from humanless_browser_use import HumanlessMCP

SNAPSHOT = json.loads((Path(__file__).parents[3] / "mcp-tools.json").read_text())


def _snapshot_tools():
    tools = SNAPSHOT["tools"] if isinstance(SNAPSHOT, dict) else SNAPSHOT
    out = []
    for t in tools:
        schema = t.get("inputSchema") or {"type": "object", "properties": {k: {"type": "string", "description": v} for k, v in (t.get("params") or {}).items()}}
        out.append(SimpleNamespace(name=t["name"], title=t.get("title"), description=t.get("description"), input_schema=schema))
    return out


def _text(s):
    return SimpleNamespace(type="text", text=s)


class FakeSession:
    def __init__(self):
        self.calls = []

    async def call_tool(self, name, args):
        self.calls.append((name, args))
        if name == "create_verification_identity":
            return SimpleNamespace(is_error=False, content=[_text("Created")], structured_content={"identity_id": f"id-{len(self.calls)}", "email": "sbx-x@usehumanless.com"})
        if name == "wait_for_verification_code" and args.get("identity_id") == "bad":
            return SimpleNamespace(is_error=True, content=[_text("identity not found")], structured_content=None)
        if name == "delete_verification_identity":
            return SimpleNamespace(is_error=False, content=[_text("deleted")], structured_content={"identity_id": args["identity_id"], "status": "deleted"})
        return SimpleNamespace(is_error=False, content=[_text("plain text result")], structured_content=None)


@pytest.fixture
def humanless():
    h = HumanlessMCP("hl_test_key")
    h.session = FakeSession()
    h.tools = _snapshot_tools()
    return h


def test_needs_a_key(monkeypatch):
    monkeypatch.delenv("HUMANLESS_API_KEY", raising=False)
    with pytest.raises(ValueError):
        HumanlessMCP()


def test_bearer_header_and_default_url(monkeypatch):
    monkeypatch.delenv("HUMANLESS_MCP_URL", raising=False)
    h = HumanlessMCP("hl_k", headers={"X-Extra": "1"})
    assert h.headers == {"Authorization": "Bearer hl_k", "X-Extra": "1"}
    assert h.url == "https://api.usehumanless.com/mcp"


def test_register_before_connect_fails():
    with pytest.raises(RuntimeError):
        HumanlessMCP("hl_k").register(Tools())


def test_register_adds_every_listed_tool_with_server_schema(humanless):
    tools = humanless.register(Tools())
    by_name = {t.name: t for t in tools.functions}
    assert set(by_name) == {t.name for t in humanless.tools}
    for t in humanless.tools:
        d = by_name[t.name].tool_def
        assert d.description == t.description
        assert set(d.parameters_json_schema["properties"]) == set(t.input_schema["properties"])
    # registering again replaces, never duplicates
    humanless.register(tools)
    assert len(tools.functions) == len(humanless.tools)


def test_register_keeps_other_actions(humanless):
    tools = Tools()

    @tools.action("my own action")
    def mine() -> str:
        return "x"

    humanless.register(tools)
    assert "mine" in {t.name for t in tools.functions}


def test_include_filters_tools():
    h = HumanlessMCP("hl_k", include=["wait_for_verification_code"])
    assert h.include == {"wait_for_verification_code"}


async def test_action_calls_server_and_returns_json(humanless):
    tools = humanless.register(Tools())
    create = next(t for t in tools.functions if t.name == "create_verification_identity")
    out = await create.function(channels=None, ttl_seconds=600)
    assert json.loads(out)["email"] == "sbx-x@usehumanless.com"
    assert humanless.session.calls[-1] == ("create_verification_identity", {"ttl_seconds": 600})  # None dropped
    assert humanless.created == ["id-1"]


async def test_text_result_passes_through(humanless):
    assert await humanless.call("get_totp_code", {"identity_id": "x"}) == "plain text result"


async def test_tool_error_becomes_model_retry(humanless):
    with pytest.raises(ModelRetry, match="identity not found"):
        await humanless.call("wait_for_verification_code", {"identity_id": "bad"})


async def test_cleanup_deletes_created_identities(humanless):
    await humanless.call("create_verification_identity")
    await humanless.call("create_verification_identity")
    await humanless.call("delete_verification_identity", {"identity_id": "id-1"})
    assert humanless.created == ["id-2"]
    await humanless.cleanup()
    assert humanless.created == []
    assert humanless.session.calls[-1] == ("delete_verification_identity", {"identity_id": "id-2"})
