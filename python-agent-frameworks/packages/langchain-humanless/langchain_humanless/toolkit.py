"""``HumanlessToolkit``: all Humanless tools sharing one client."""

from __future__ import annotations

from typing import List, Optional

from humanless import Humanless
from humanless_agent_tools import HumanlessAgentClient, mint_sandbox_key, select_tools
from langchain_core.tools import BaseTool, BaseToolkit
from pydantic import ConfigDict, Field, SecretStr

from .tools import TOOL_CLASSES


class HumanlessToolkit(BaseToolkit):
    """Humanless identity tools for LangChain / LangGraph agents: email inboxes with parsed OTP codes and magic
    links, TOTP, authenticator import (QR / otpauth / setup key) and backup codes.

    Setup:
        ``pip install -U langchain-humanless`` and ``export HUMANLESS_API_KEY=...`` (prefer a scoped per-agent
        key). Use only for apps and accounts you own or are authorized to use or test.

    Instantiate:
        .. code-block:: python

            from langchain_humanless import HumanlessToolkit

            toolkit = HumanlessToolkit()  # or HumanlessToolkit(api_key="hl_live_...")
            tools = toolkit.get_tools()

    Use within an agent:
        .. code-block:: python

            from langchain.agents import create_agent

            agent = create_agent(model, tools=toolkit.get_tools())  # any tool-calling chat model

    Args:
        api_key: Humanless API key. Default: ``HUMANLESS_API_KEY``.
        base_url: API base URL. Default: ``HUMANLESS_BASE_URL`` or ``https://api.usehumanless.com``.
        client: A ready ``humanless.Humanless`` or ``HumanlessAgentClient`` (overrides api_key/base_url).
        include: Only these tool names (default: all).
        exclude: Leave out these tool names (e.g. ``["delete_verification_identity"]``).
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    api_key: Optional[SecretStr] = None
    base_url: Optional[str] = None
    client: Optional[object] = Field(default=None, exclude=True)
    include: Optional[List[str]] = None
    exclude: Optional[List[str]] = None

    @classmethod
    def from_sandbox(cls, *, base_url: Optional[str] = None, **kwargs: object) -> "HumanlessToolkit":
        """A toolkit on a free 1-hour sandbox key (email/TOTP only; only receives mail from the Humanless demo
        app at https://api.usehumanless.com/demo/acme). Good for trying the tools out."""
        key = mint_sandbox_key(base_url=base_url)["key"]
        return cls(api_key=SecretStr(key), base_url=base_url, **kwargs)  # type: ignore[arg-type]

    def _agent_client(self) -> HumanlessAgentClient:
        if isinstance(self.client, HumanlessAgentClient):
            return self.client
        if isinstance(self.client, Humanless):
            return HumanlessAgentClient(client=self.client)
        if self.client is not None:
            raise TypeError("client must be a humanless.Humanless or HumanlessAgentClient")
        key = self.api_key.get_secret_value() if self.api_key is not None else None
        return HumanlessAgentClient(key, base_url=self.base_url)

    def get_tools(self) -> List[BaseTool]:
        """One tool per Humanless operation, all sharing one client."""
        client = self._agent_client()
        defs = select_tools(self.include, self.exclude)
        return [TOOL_CLASSES[d.name](api_wrapper=client) for d in defs]
