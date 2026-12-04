"""Humanless tool spec: identity for AI agents (email inboxes with parsed OTP codes / magic links, TOTP,
authenticator import and backup codes). Use only for apps and accounts you own or are authorized to use or test."""

from typing import Annotated, Any, List, Literal, Optional, Sequence

from humanless import Humanless
from humanless_agent_tools import (
    TOOL_NAMES,
    TOOLS,
    WAIT_DEFAULT_TIMEOUT_S,
    D,
    HumanlessAgentClient,
    mint_sandbox_key,
    select_tools,
)
from llama_index.core.tools.tool_spec.base import BaseToolSpec


class HumanlessToolSpec(BaseToolSpec):
    """Humanless tool spec. Each tool returns the text the model should read; API errors come back as an
    ``Error <status> <code>: ...`` string so the agent can recover."""

    spec_functions = list(TOOL_NAMES)

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        client: Optional[Any] = None,
        include: Optional[Sequence[str]] = None,
        exclude: Optional[Sequence[str]] = None,
    ) -> None:
        """
        Args:
            api_key: Humanless API key. Default: ``HUMANLESS_API_KEY`` (prefer a scoped per-agent key).
            base_url: Default: ``HUMANLESS_BASE_URL`` or ``https://api.usehumanless.com``.
            client: A ready ``humanless.Humanless`` or ``HumanlessAgentClient``.
            include: Only these tools (default: all). exclude: leave these out.
        """
        if isinstance(client, HumanlessAgentClient):
            self.client = client
        elif isinstance(client, Humanless):
            self.client = HumanlessAgentClient(client=client)
        elif client is None:
            self.client = HumanlessAgentClient(api_key, base_url=base_url)
        else:
            raise TypeError("client must be a humanless.Humanless or HumanlessAgentClient")
        if include is not None or exclude is not None:
            self.spec_functions = [d.name for d in select_tools(include, exclude)]

    @classmethod
    def from_sandbox(cls, *, base_url: Optional[str] = None, **kwargs: Any) -> "HumanlessToolSpec":
        """A spec on a free 1-hour sandbox key (email/TOTP only; only receives mail from the Humanless demo app)."""
        return cls(mint_sandbox_key(base_url=base_url)["key"], base_url=base_url, **kwargs)

    def _call(self, name: str, **kwargs: Any) -> str:
        args = {k: v for k, v in kwargs.items() if v is not None}
        return TOOLS[name].run(self.client, args).text

    def create_verification_identity(
        self,
        channels: Annotated[Optional[List[Literal["email", "totp"]]], D.channels] = None,
        ttl_seconds: Annotated[Optional[int], D.ttl_seconds] = None,
        domain: Annotated[Optional[str], D.domain] = None,
        declared_platforms: Annotated[Optional[List[str]], D.declared_platforms] = None,
    ) -> str:
        return self._call(
            "create_verification_identity",
            channels=channels,
            ttl_seconds=ttl_seconds,
            domain=domain,
            declared_platforms=declared_platforms,
        )

    def wait_for_verification_code(
        self,
        identity_id: Annotated[str, D.identity_id],
        channel: Annotated[Literal["any", "email"], D.wait_channel] = "any",
        timeout_seconds: Annotated[float, D.timeout_seconds] = WAIT_DEFAULT_TIMEOUT_S,
        since_unix_ms: Annotated[Optional[int], D.since_unix_ms] = None,
    ) -> str:
        return self._call(
            "wait_for_verification_code",
            identity_id=identity_id,
            channel=channel,
            timeout_seconds=timeout_seconds,
            since_unix_ms=since_unix_ms,
        )

    def get_totp_code(
        self,
        identity_id: Annotated[str, D.identity_id],
        authenticator_id: Annotated[Optional[str], D.authenticator_id] = None,
        issuer: Annotated[Optional[str], D.issuer_pick] = None,
    ) -> str:
        return self._call("get_totp_code", identity_id=identity_id, authenticator_id=authenticator_id, issuer=issuer)

    def enroll_authenticator(
        self,
        identity_id: Annotated[str, D.identity_id_auth],
        otpauth_uri: Annotated[Optional[str], D.otpauth_uri] = None,
        secret: Annotated[Optional[str], D.secret] = None,
        qr_image_base64: Annotated[Optional[str], D.qr_image_base64] = None,
        issuer: Annotated[Optional[str], D.issuer] = None,
        label: Annotated[Optional[str], D.label] = None,
        algorithm: Annotated[Optional[str], D.algorithm] = None,
        digits: Annotated[Optional[Literal[6, 8]], D.digits] = None,
        period: Annotated[Optional[int], D.period] = None,
    ) -> str:
        return self._call(
            "enroll_authenticator",
            identity_id=identity_id,
            otpauth_uri=otpauth_uri,
            secret=secret,
            qr_image_base64=qr_image_base64,
            issuer=issuer,
            label=label,
            algorithm=algorithm,
            digits=digits,
            period=period,
        )

    def list_authenticators(self, identity_id: Annotated[str, D.identity_id_list]) -> str:
        return self._call("list_authenticators", identity_id=identity_id)

    def get_authenticator_code(
        self,
        identity_id: Annotated[str, D.identity_id_auth],
        authenticator_id: Annotated[Optional[str], D.authenticator_id_any] = None,
        issuer: Annotated[Optional[str], D.issuer_alt] = None,
    ) -> str:
        return self._call(
            "get_authenticator_code", identity_id=identity_id, authenticator_id=authenticator_id, issuer=issuer
        )

    def store_backup_codes(
        self,
        identity_id: Annotated[str, D.identity_id_auth],
        authenticator_id: Annotated[str, D.authenticator_id_enrolled],
        codes: Annotated[List[str], D.codes],
    ) -> str:
        return self._call("store_backup_codes", identity_id=identity_id, authenticator_id=authenticator_id, codes=codes)

    def use_backup_code(
        self,
        identity_id: Annotated[str, D.identity_id_auth],
        authenticator_id: Annotated[str, D.authenticator_id_listed],
    ) -> str:
        return self._call("use_backup_code", identity_id=identity_id, authenticator_id=authenticator_id)

    def revoke_authenticator(
        self,
        identity_id: Annotated[str, D.identity_id_auth],
        authenticator_id: Annotated[str, D.authenticator_id_any],
    ) -> str:
        return self._call("revoke_authenticator", identity_id=identity_id, authenticator_id=authenticator_id)

    def delete_verification_identity(self, identity_id: Annotated[str, D.identity_id]) -> str:
        return self._call("delete_verification_identity", identity_id=identity_id)

    def list_identities(
        self,
        include_ended: Annotated[bool, D.include_ended] = False,
        limit: Annotated[int, D.limit] = 50,
        cursor: Annotated[Optional[str], D.cursor] = None,
    ) -> str:
        return self._call("list_identities", include_ended=include_ended, limit=limit, cursor=cursor)


# Tool descriptions: one source of truth shared with the LangChain / CrewAI / MCP tools.
for _name in TOOL_NAMES:
    getattr(HumanlessToolSpec, _name).__doc__ = TOOLS[_name].description
del _name
