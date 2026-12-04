"""langchain-tests integration suite, run against the in-memory fake API (no network)."""

from typing import Any, Dict

from humanless_agent_tools.testing import FakeHumanlessAPI
from langchain_humanless import HumanlessCreateIdentityTool, HumanlessListIdentitiesTool
from langchain_tests.integration_tests import ToolsIntegrationTests


class TestCreateIdentityToolIntegration(ToolsIntegrationTests):
    @property
    def tool_constructor(self):
        return HumanlessCreateIdentityTool

    @property
    def tool_constructor_params(self) -> Dict[str, Any]:
        return {"api_wrapper": FakeHumanlessAPI().agent_client()}

    @property
    def tool_invoke_params_example(self) -> Dict[str, Any]:
        return {"channels": ["email"]}


class TestListIdentitiesToolIntegration(ToolsIntegrationTests):
    @property
    def tool_constructor(self):
        return HumanlessListIdentitiesTool

    @property
    def tool_constructor_params(self) -> Dict[str, Any]:
        return {"api_wrapper": FakeHumanlessAPI().agent_client()}

    @property
    def tool_invoke_params_example(self) -> Dict[str, Any]:
        return {"limit": 10}
