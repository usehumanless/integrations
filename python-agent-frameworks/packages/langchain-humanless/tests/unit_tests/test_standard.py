"""LangChain standard tests (langchain-tests) for a representative pair of tools."""

from typing import Any, Dict, Type

from langchain_humanless import HumanlessCreateIdentityTool, HumanlessWaitForCodeTool
from langchain_tests.unit_tests import ToolsUnitTests


class TestCreateIdentityToolUnit(ToolsUnitTests):
    @property
    def tool_constructor(self) -> Type[HumanlessCreateIdentityTool]:
        return HumanlessCreateIdentityTool

    @property
    def tool_constructor_params(self) -> Dict[str, Any]:
        from humanless_agent_tools.testing import FakeHumanlessAPI

        return {"api_wrapper": FakeHumanlessAPI().agent_client()}

    @property
    def tool_invoke_params_example(self) -> Dict[str, Any]:
        return {"channels": ["email", "totp"], "ttl_seconds": 600}

    @property
    def init_from_env_params(self):
        return {"HUMANLESS_API_KEY": "hl_env_key"}, {}, {"name": "create_verification_identity"}


class TestWaitToolUnit(ToolsUnitTests):
    @property
    def tool_constructor(self) -> Type[HumanlessWaitForCodeTool]:
        return HumanlessWaitForCodeTool

    @property
    def tool_constructor_params(self) -> Dict[str, Any]:
        from humanless_agent_tools.testing import FakeHumanlessAPI

        return {"api_wrapper": FakeHumanlessAPI().agent_client()}

    @property
    def tool_invoke_params_example(self) -> Dict[str, Any]:
        return {"identity_id": "idn_123", "timeout_seconds": 5}
