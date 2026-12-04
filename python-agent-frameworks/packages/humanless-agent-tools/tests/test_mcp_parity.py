"""Tool names and descriptions must match the Humanless MCP server verbatim (snapshot of production tools/list in
the repo's mcp-tools.json). SMS-only options are not exposed, so only the parameters these tools have are compared."""

import json
from pathlib import Path

import pytest

from humanless_agent_tools import TOOL_NAMES, TOOLS

SNAPSHOT = Path(__file__).resolve().parents[4] / "mcp-tools.json"

pytestmark = pytest.mark.skipif(not SNAPSHOT.exists(), reason="mcp-tools.json snapshot not found (sdist install)")


def _snapshot() -> dict:
    return {t["name"]: t for t in json.loads(SNAPSHOT.read_text())["tools"]}


def test_same_tool_names() -> None:
    assert sorted(TOOL_NAMES) == sorted(_snapshot())


@pytest.mark.parametrize("name", TOOL_NAMES)
def test_title_and_description_verbatim(name: str) -> None:
    mcp = _snapshot()[name]
    assert TOOLS[name].title == mcp["title"]
    assert TOOLS[name].description == mcp["description"]


@pytest.mark.parametrize("name", TOOL_NAMES)
def test_param_descriptions_verbatim(name: str) -> None:
    mcp = _snapshot()[name]["params"]
    fields = TOOLS[name].args_schema.model_fields
    assert set(fields) <= set(mcp), f"{name} has params the MCP tool lacks: {set(fields) - set(mcp)}"
    for param, field in fields.items():
        assert field.description == mcp[param], f"{name}.{param}"
