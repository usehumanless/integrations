"""Framework-agnostic tool definitions: name, description, input schema and handler.

Each handler returns a :class:`ToolResult`: ``text`` for the model (same wording as the Humanless MCP server)
and ``data`` (the API's JSON) for programs. API errors become ``ToolResult(is_error=True)`` instead of raising,
so an agent can read the error and recover.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Type

from humanless import HumanlessError, HumanlessTimeoutError
from pydantic import BaseModel, ValidationError

from ._client import HumanlessAgentClient
from ._schemas import (
    AuthenticatorInput,
    CreateIdentityInput,
    EnrollAuthenticatorInput,
    GetAuthenticatorCodeInput,
    GetTotpInput,
    IdentityInput,
    ListAuthenticatorsInput,
    ListIdentitiesInput,
    StoreBackupCodesInput,
    UseBackupCodeInput,
    WaitInput,
)

USE_POLICY = (
    "Use only for apps and accounts you own or are authorized to use or test. Never create bulk or fake accounts "
    "or bypass someone else's verification."
)


@dataclass
class ToolResult:
    text: str
    data: Dict[str, Any] = field(default_factory=dict)
    is_error: bool = False


Handler = Callable[[HumanlessAgentClient, Any], ToolResult]


@dataclass(frozen=True)
class ToolDef:
    name: str
    title: str
    description: str
    args_schema: Type[BaseModel]
    handler: Handler
    read_only: bool = False
    destructive: bool = False
    #: Output is a secret (backup codes): adapters may hide it from later turns.
    sensitive: bool = False

    def run(self, client: HumanlessAgentClient, args: Mapping[str, Any]) -> ToolResult:
        """Validate ``args`` against the schema and call the API. Never raises for API or validation errors."""
        try:
            parsed = self.args_schema.model_validate(dict(args))
        except ValidationError as e:
            msgs = "; ".join(f"{'.'.join(str(p) for p in err['loc']) or 'input'}: {err['msg']}" for err in e.errors())
            return ToolResult(f"Invalid arguments for {self.name}: {msgs}", {"error": {"code": "invalid_arguments"}}, True)
        try:
            return self.handler(client, parsed)
        except HumanlessError as e:
            return error_result(e)


def error_result(e: HumanlessError) -> ToolResult:
    parts = [f"Error {e.status} {e.code}: {e.message}"]
    if e.retry_after_seconds is not None:
        parts.append(f"Retry after {e.retry_after_seconds} seconds.")
    err: Dict[str, Any] = {
        "status": e.status,
        "code": e.code,
        "message": e.message,
        "retry_after_seconds": e.retry_after_seconds,
    }
    if e.details:
        err["details"] = e.details
    return ToolResult("\n".join(parts), {"error": err}, True)


# ---------------------------------------------------------------------------------------------- handlers


def _create(c: HumanlessAgentClient, a: CreateIdentityInput) -> ToolResult:
    idn = c.create_identity(
        a.channels, domain=a.domain, ttl_seconds=a.ttl_seconds, declared_platforms=a.declared_platforms
    )
    lines = [f"Created verification identity {idn['identity_id']} (expires {idn.get('expires_at')})."]
    if idn.get("email"):
        lines.append(f"Email: {idn['email']}")
    if idn.get("totp_secret"):
        lines.append(f"TOTP secret (base32): {idn['totp_secret']}")
    lines.append(
        "Next: enter these details in the sign-up form, submit it, then call wait_for_verification_code with "
        f'identity_id "{idn["identity_id"]}".'
    )
    return ToolResult("\n".join(lines), idn)


def _message_text(m: Mapping[str, Any]) -> str:
    lines: List[str] = []
    if m.get("code"):
        lines.append(f"OTP: {m['code']}")
    if m.get("url"):
        lines.append(f"Magic link: {m['url']}")
    if not m.get("code") and not m.get("url"):
        lines.append("A message arrived but no code or link was detected; read the snippet below.")
    subj = f" (subject: {m['subject']})" if m.get("subject") else ""
    lines.append(f"From: {m.get('sender')} via {m.get('channel')}{subj}")
    lines.append(f"Received at: {m.get('received_at')}")
    if m.get("raw_snippet"):
        lines.append(f"Snippet: {m['raw_snippet']}")
    return "\n".join(lines)


def _wait(c: HumanlessAgentClient, a: WaitInput) -> ToolResult:
    try:
        msg = c.wait_for_message(a.identity_id, channel=a.channel, timeout=a.timeout_seconds, since_ms=a.since_unix_ms)
    except HumanlessTimeoutError:
        return ToolResult(
            f"No message arrived within {a.timeout_seconds:g} seconds. Nothing is wrong yet: make sure the form was "
            "submitted, then call wait_for_verification_code again with the same identity_id.",
            {"status": "timeout", "identity_id": a.identity_id, "message": None},
        )
    return ToolResult(_message_text(msg), {"status": "received", "identity_id": a.identity_id, "message": msg})


def _code_text(t: Mapping[str, Any], prefix: str) -> str:
    who = f" for {t['issuer']}" if t.get("issuer") else ""
    s = f"{prefix}{who}: {t['code']} (valid for {t['seconds_remaining']} more seconds)"
    if t.get("next_code"):
        s += f". Next code: {t['next_code']} (use it if the current one expires before you submit)"
    return s


def _totp(c: HumanlessAgentClient, a: GetTotpInput) -> ToolResult:
    t = c.get_totp(a.identity_id, authenticator_id=a.authenticator_id, issuer=a.issuer)
    return ToolResult(_code_text(t, "TOTP code"), t)


def _enroll(c: HumanlessAgentClient, a: EnrollAuthenticatorInput) -> ToolResult:
    r = c.enroll_authenticator(
        a.identity_id,
        otpauth_uri=a.otpauth_uri,
        secret=a.secret,
        qr_image=a.qr_image_base64,
        issuer=a.issuer,
        label=a.label,
        algorithm=a.algorithm,
        digits=a.digits,
        period=a.period,
    )
    who = ""
    if r.get("issuer"):
        who = f" ({r['issuer']}{': ' + r['label'] if r.get('label') else ''})"
    text = (
        f"Enrolled authenticator {r['authenticator_id']}{who}. Current code: {r['current_code']} "
        f"(valid for {r['seconds_remaining']} more seconds). Type it into the site's confirmation field now; "
        "later codes come from get_authenticator_code."
    )
    if r.get("warning"):
        text += f" WARNING: {r['warning']}"
    return ToolResult(text, r)


def _list_auth(c: HumanlessAgentClient, a: ListAuthenticatorsInput) -> ToolResult:
    items = c.list_authenticators(a.identity_id)
    lines = [
        f"{x['authenticator_id']} issuer={x.get('issuer') or '-'} label={x.get('label') or '-'} "
        f"{x.get('algorithm')}/{x.get('digits')} digits/{x.get('period')}s backup_codes_left={x.get('backup_codes_remaining')}"
        for x in items
    ] or ["No authenticators on this identity. Enroll one with enroll_authenticator."]
    return ToolResult("\n".join(lines), {"authenticators": items})


def _auth_code(c: HumanlessAgentClient, a: GetAuthenticatorCodeInput) -> ToolResult:
    if a.authenticator_id is not None:
        t = c.get_authenticator_code(a.identity_id, a.authenticator_id)
    else:
        t = c.get_totp(a.identity_id, issuer=a.issuer)
    return ToolResult(_code_text(t, "Code"), t)


def _store_backup(c: HumanlessAgentClient, a: StoreBackupCodesInput) -> ToolResult:
    r = c.store_backup_codes(a.identity_id, a.authenticator_id, a.codes)
    return ToolResult(f"Stored {r['stored']} backup codes for authenticator {r['authenticator_id']}.", r)


def _use_backup(c: HumanlessAgentClient, a: UseBackupCodeInput) -> ToolResult:
    r = c.use_backup_code(a.identity_id, a.authenticator_id)
    return ToolResult(
        f"Backup code: {r['code']} ({r['remaining']} unused codes left; this one is now marked used).", r
    )


def _revoke(c: HumanlessAgentClient, a: AuthenticatorInput) -> ToolResult:
    r = c.revoke_authenticator(a.identity_id, a.authenticator_id)
    return ToolResult(
        f"Authenticator {r['authenticator_id']} is revoked; its secret and backup codes are destroyed.", r
    )


def _delete(c: HumanlessAgentClient, a: IdentityInput) -> ToolResult:
    r = c.delete_identity(a.identity_id)
    return ToolResult(f"Deleted identity {r['identity_id']}.", r)


def _list_ids(c: HumanlessAgentClient, a: ListIdentitiesInput) -> ToolResult:
    page = c.list_identities(status="all" if a.include_ended else "active", limit=a.limit, cursor=a.cursor)
    lines = [
        f"{i['identity_id']} [{i.get('status')}] channels={','.join(i.get('channels') or [])}"
        + (f" email={i['email']}" if i.get("email") else "")
        + f" expires={i.get('expires_at')}"
        for i in page.get("identities", [])
    ] or ["No identities found."]
    if page.get("next_cursor"):
        lines.append(f'More: call list_identities again with cursor "{page["next_cursor"]}".')
    return ToolResult("\n".join(lines), page)


# ---------------------------------------------------------------------------------------------- registry

TOOLS: Dict[str, ToolDef] = {
    t.name: t
    for t in [
        ToolDef(
            "create_verification_identity",
            "Create verification identity",
            "Create a disposable identity for testing sign-up, login or 2FA on an app you own or are authorized to "
            "test. Returns an email address (channel \"email\"), a phone number that receives SMS (channel \"sms\", needs "
            "credits or an SMS plan) and/or a TOTP secret to enroll as an authenticator app (channel \"totp\"). Each identity lives up to "
            "24 hours (ttl_seconds). Use the returned identity_id with wait_for_verification_code. Delete it with "
            "delete_verification_identity when finished. If the identity will receive codes from a major consumer "
            "platform (Google, Apple, Microsoft, Meta, Amazon, ...) because it is the OWNER'S OWN account or test "
            "account there, pass declared_platforms (e.g. [\"google\"]); otherwise those codes can pause the identity "
            "pending an abuse review. Never declare accounts the owner is not entitled to use.",
            CreateIdentityInput,
            _create,
        ),
        ToolDef(
            "wait_for_verification_code",
            "Wait for verification code",
            "Block until the next email or SMS arrives for an identity, then return the extracted OTP code and/or "
            "magic link (shown as \"OTP: <code>\" / \"Magic link: <url>\"). Call it right after submitting the form that "
            "sends the code; do not sleep first. Each message is returned once. If nothing arrives before the timeout "
            "the result says so (not an error) and you can simply call again. Pass since_unix_ms (a time just before "
            "you triggered the message) to also catch a message that arrived before you started waiting.",
            WaitInput,
            _wait,
        ),
        ToolDef(
            "get_totp_code",
            "Get TOTP code",
            "Return the current authenticator (TOTP) code for an identity created with the \"totp\" channel, and how "
            "many seconds it stays valid. If seconds_remaining is very low, wait for it to roll over and call again. "
            "If the identity has imported authenticators (enroll_authenticator), pass authenticator_id or issuer to "
            "get the code of that one.",
            GetTotpInput,
            _totp,
            read_only=True,
        ),
        ToolDef(
            "enroll_authenticator",
            "Enroll authenticator",
            "Save a TOTP authenticator (the 2FA \"authenticator app\" setup) for an identity, on an account you own or "
            "are authorized to test. Pass exactly one of: otpauth_uri (otpauth://totp/...), secret (the base32 setup "
            "key shown under \"can't scan the code?\", with optional issuer/label/digits/period/algorithm) or "
            "qr_image_base64 (a PNG/JPEG screenshot of the QR code, at most 2 MB). Returns authenticator_id and the "
            "current code to type into the site's confirmation field. The secret is stored encrypted and is never "
            "shown again: later codes come from get_authenticator_code. If the site then shows backup/recovery codes, "
            "save them with store_backup_codes.",
            EnrollAuthenticatorInput,
            _enroll,
        ),
        ToolDef(
            "list_authenticators",
            "List authenticators",
            "List the authenticators enrolled on an identity (issuer, label, parameters, backup codes left). Never "
            "shows secrets.",
            ListAuthenticatorsInput,
            _list_auth,
            read_only=True,
        ),
        ToolDef(
            "get_authenticator_code",
            "Get authenticator code",
            "Return the current code of an imported authenticator (pick it by authenticator_id, or by issuer when only "
            "one matches) and how many seconds it stays valid. Near the end of a period next_code is included too.",
            GetAuthenticatorCodeInput,
            _auth_code,
            read_only=True,
        ),
        ToolDef(
            "store_backup_codes",
            "Store backup codes",
            "Save the backup / recovery codes a site shows when 2FA is turned on, for one authenticator. Replaces any "
            "codes stored before. They are stored encrypted; use_backup_code hands them out one at a time.",
            StoreBackupCodesInput,
            _store_backup,
            sensitive=True,
        ),
        ToolDef(
            "use_backup_code",
            "Use backup code",
            "Take the next unused backup code of an authenticator and mark it used (each code is handed out once). "
            "Only use it when an authenticator code is not accepted or the site asks for a recovery code.",
            UseBackupCodeInput,
            _use_backup,
            sensitive=True,
        ),
        ToolDef(
            "revoke_authenticator",
            "Revoke authenticator",
            "Remove an imported authenticator from an identity (e.g. one enrolled by mistake, or a duplicate that "
            "makes issuer lookups ambiguous). Its secret and backup codes are destroyed and cannot be recovered. Safe "
            "to call more than once. Turn 2FA off at the site first if the account must stay usable.",
            AuthenticatorInput,
            _revoke,
            destructive=True,
        ),
        ToolDef(
            "delete_verification_identity",
            "Delete verification identity",
            "Delete an identity when you are done with it (frees a slot under the plan's active-identity limit). Its "
            "email address stops receiving mail. Safe to call more than once.",
            IdentityInput,
            _delete,
            destructive=True,
        ),
        ToolDef(
            "list_identities",
            "List identities",
            "List the identities this API key can use, newest first: email address, phone, channels, status and "
            "expiry. Use it to find an existing identity (for example one the account owner gave you) instead of "
            "creating a new one. Pass include_ended to also see deleted/expired identities, and cursor (the previous "
            "next_cursor) for the next page.",
            ListIdentitiesInput,
            _list_ids,
            read_only=True,
        ),
    ]
}

TOOL_NAMES: List[str] = list(TOOLS)


def select_tools(include: Optional[Sequence[str]] = None, exclude: Optional[Sequence[str]] = None) -> List[ToolDef]:
    """The tool definitions to expose, in registry order. Unknown names raise ``ValueError``."""
    for n in list(include or []) + list(exclude or []):
        if n not in TOOLS:
            raise ValueError(f"Unknown Humanless tool {n!r}. Known: {', '.join(TOOL_NAMES)}")
    names = [n for n in TOOL_NAMES if (include is None or n in include) and n not in (exclude or [])]
    return [TOOLS[n] for n in names]
