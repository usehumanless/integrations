"""Humanless over MCP for browser-use 1.0.

browser-use 1.0 dropped its MCPClient; its migration note says to "call the MCP server from a plain @tools.action
function". ``HumanlessMCP`` does that for every tool the Humanless MCP server lists: it opens one MCP session
(streamable HTTP, ``Authorization: Bearer <key>``), reads ``tools/list`` and adds each tool to a browser-use ``Tools``
with the server's own name, description and JSON schema. A call goes straight to the server, so the agent gets exactly
what an MCP client (Claude, Cursor, ...) gets, including new tools the day the server ships them.

    async with HumanlessMCP() as humanless:      # HUMANLESS_API_KEY
        tools = humanless.register(Tools())
        await Agent(task, llm=..., browser=..., tools=tools).run()
    # identities the agent created are deleted on exit (keep_identities=True to keep them)
"""

from __future__ import annotations

import json
import os
from contextlib import AsyncExitStack
from typing import Any, Iterable, Optional

import httpx2
from browser_use import Tools
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic_ai import ModelRetry, Tool

DEFAULT_MCP_URL = "https://api.usehumanless.com/mcp"

MCP_HINT = """
Humanless tools give you a real email inbox and authenticator codes for sign-up, login and 2FA:
- Need an email address for a form? Call create_verification_identity and use the email it returns.
- After submitting a form that sends a code or a magic link, call wait_for_verification_code (it waits for the
  message) and type the code, or open the url.
- A site shows a 2FA setup QR code / otpauth:// URI / setup key: call enroll_authenticator with it, then type the code.
- A site asks for an authenticator (TOTP) code at login: call get_authenticator_code (or get_totp_code).
Never guess a code: always get it from these tools.
"""


def _result(res: Any) -> Any:
    """An MCP CallToolResult as the model should see it: the structured result when the server sends one, else text."""
    text = "\n".join(c.text for c in res.content if getattr(c, "type", None) == "text")
    if res.is_error:
        raise ModelRetry(text or "Humanless tool error")  # the model sees the message and can retry or change course
    if res.structured_content is not None:
        return res.structured_content
    return text


class HumanlessMCP:
    """One MCP session to Humanless, exposed as browser-use custom actions."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        url: Optional[str] = None,
        include: Optional[Iterable[str]] = None,
        keep_identities: bool = False,
        headers: Optional[dict[str, str]] = None,
    ):
        self.api_key = api_key or os.environ.get("HUMANLESS_API_KEY")
        if not self.api_key:
            raise ValueError("Pass api_key or set HUMANLESS_API_KEY (or mint a sandbox key: create_sandbox_key())")
        self.url = url or os.environ.get("HUMANLESS_MCP_URL", DEFAULT_MCP_URL)
        self.include = set(include) if include is not None else None
        self.keep_identities = keep_identities
        self.headers = {"Authorization": f"Bearer {self.api_key}", **(headers or {})}
        self.session: Optional[ClientSession] = None
        self.tools: list[Any] = []  # the server's tools/list (mcp.types.Tool)
        self.created: list[str] = []  # identity ids the agent created through create_verification_identity
        self._stack: Optional[AsyncExitStack] = None

    async def __aenter__(self) -> "HumanlessMCP":
        await self.connect()
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.close()

    async def connect(self) -> None:
        stack = AsyncExitStack()
        try:
            http = await stack.enter_async_context(httpx2.AsyncClient(headers=self.headers, timeout=120))
            read, write = await stack.enter_async_context(streamable_http_client(self.url, http_client=http))
            session = await stack.enter_async_context(ClientSession(read, write))
            await session.initialize()
            listed = await session.list_tools()
        except BaseException:
            await stack.aclose()
            raise
        self._stack, self.session = stack, session
        self.tools = [t for t in listed.tools if self.include is None or t.name in self.include]

    async def call(self, name: str, arguments: Optional[dict[str, Any]] = None) -> Any:
        """Call one Humanless MCP tool; returns its structured result (or text). Raises ModelRetry on a tool error."""
        if self.session is None:
            raise RuntimeError("HumanlessMCP is not connected: use `async with HumanlessMCP() as h` or await connect()")
        args = {k: v for k, v in (arguments or {}).items() if v is not None}
        out = _result(await self.session.call_tool(name, args))
        if name == "create_verification_identity" and isinstance(out, dict) and out.get("identity_id"):
            self.created.append(out["identity_id"])
        elif name == "delete_verification_identity" and args.get("identity_id") in self.created:
            self.created.remove(args["identity_id"])
        return out

    def _tool(self, t: Any) -> Tool:
        name = t.name

        async def call(**kwargs: Any) -> Any:
            out = await self.call(name, kwargs)
            return out if isinstance(out, str) else json.dumps(out, default=str)

        call.__name__ = name
        schema = dict(t.input_schema or {"type": "object", "properties": {}})
        schema.setdefault("type", "object")
        schema.setdefault("properties", {})
        return Tool.from_schema(call, name=name, description=t.description or t.title or name, json_schema=schema)

    def register(self, tools: Tools) -> Tools:
        """Add every listed Humanless MCP tool to ``tools`` (replacing actions of the same name). Returns ``tools``."""
        if self.session is None:
            raise RuntimeError("connect first: `async with HumanlessMCP() as humanless: humanless.register(Tools())`")
        names = {t.name for t in self.tools}
        tools.functions = [f for f in tools.functions if f.name not in names] + [self._tool(t) for t in self.tools]
        return tools

    async def cleanup(self) -> None:
        """Delete every identity the agent created through this session."""
        for identity_id in list(self.created):
            try:
                await self.call("delete_verification_identity", {"identity_id": identity_id})
            except Exception:
                pass
            if identity_id in self.created:
                self.created.remove(identity_id)

    async def close(self) -> None:
        if self._stack is None:
            return
        try:
            if not self.keep_identities:
                await self.cleanup()
        finally:
            stack, self._stack, self.session = self._stack, None, None
            await stack.aclose()
