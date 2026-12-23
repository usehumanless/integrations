"""Agent sign-in options and delivery receipts."""
import re
import json
from datetime import datetime
from uuid import UUID

import requests


def sign_in_options(key, identity_id, origin):
    if not key:
        raise ValueError("Configure a Humanless API key.")
    try:
        identity = str(UUID(str(identity_id)))
    except ValueError:
        raise ValueError("Expected a Humanless identity UUID.") from None
    if not isinstance(origin, str) or not re.fullmatch(
        r"https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?/?", origin
    ):
        raise ValueError("Enter an HTTPS origin without a path, credentials or query.")
    site = origin.lower().rstrip("/").removesuffix(":443")

    def has_saved(kind):
        try:
            response = requests.get(
                f"https://api.usehumanless.com/v1/identities/{identity}/{kind}",
                headers={"Authorization": f"Bearer {key}"},
                timeout=(5, 10), allow_redirects=False,
            )
        except requests.RequestException:
            raise ValueError("Could not reach Humanless.") from None
        if response.status_code != 200:
            raise ValueError(f"Humanless returned HTTP {response.status_code}.")
        try:
            rows = response.json()[kind]
            if not isinstance(rows, list) or not all(
                isinstance(row, dict) and isinstance(row.get("origin"), str) for row in rows
            ):
                raise ValueError
            return any(row["origin"] == site for row in rows)
        except (ValueError, KeyError, TypeError):
            raise ValueError("Invalid Humanless metadata.") from None

    return {"has_session": has_saved("sessions"), "has_login": has_saved("logins")}


def delivery(key, identity_id, since_ms):
    try:
        inbox = str(UUID(str(identity_id)))
        if isinstance(since_ms, bool) or not str(since_ms).isdigit():
            raise ValueError
        since = int(since_ms)
        if not 1_000_000_000_000 <= since < 10_000_000_000_000:
            raise ValueError
    except (ValueError, TypeError):
        raise ValueError("Expected an inbox UUID and a 13-digit Unix timestamp in milliseconds.") from None
    if not key:
        raise ValueError("Configure HUMANLESS_API_KEY for this agent.")
    try:
        res = requests.get(
            f"https://api.usehumanless.com/v1/identities/{inbox}/wait",
            params={"since": since, "channel": "email", "timeout": 10},
            headers={"Authorization": f"Bearer {key}"},
            timeout=(5, 15), allow_redirects=False,
        )
    except requests.RequestException:
        raise ValueError("Could not reach Humanless.") from None
    if res.status_code == 408:
        return {"status": "timeout"}
    if res.status_code == 202:
        return {"status": "approval_pending"}
    if res.status_code != 200:
        raise ValueError(f"Humanless returned HTTP {res.status_code}.")
    try:
        msg = res.json()
        if msg["channel"] != "email":
            raise ValueError
        stamp = datetime.fromisoformat(msg["received_at"].replace("Z", "+00:00"))
        if stamp.tzinfo is None or round(stamp.timestamp() * 1000) < since:
            raise ValueError
    except (ValueError, KeyError, AttributeError, TypeError):
        raise ValueError("Invalid delivery receipt.") from None
    return {"status": "received", "received_at": stamp.isoformat()}


def handle(args, **kwargs):
    from agent.secret_scope import get_secret

    try:
        result = delivery(get_secret("HUMANLESS_API_KEY"), args.get("identity_id"), args.get("since_ms"))
    except ValueError as exc:
        result = {"error": str(exc)}
    return json.dumps(result)


def register(ctx):
    ctx.register_tool(
        name="humanless_sign_in_options", toolset="humanless", handler=handle_options,
        requires_env=["HUMANLESS_API_KEY"],
        schema={
            "name": "humanless_sign_in_options",
            "description": "Check one authorized site's saved session and login availability. A saved session can still be revoked.",
            "parameters": {
                "type": "object",
                "properties": {
                    "identity_id": {"type": "string", "description": "Authorized Humanless identity UUID"},
                    "origin": {"type": "string", "description": "HTTPS origin without path, e.g. https://app.example.org"},
                },
                "required": ["identity_id", "origin"],
                "additionalProperties": False,
            },
        },
    )
    name = "humanless_email_delivery"
    ctx.register_tool(
        name=name, toolset="humanless", handler=handle,
        requires_env=["HUMANLESS_API_KEY"],
        schema={
            "name": name,
            "description": "Check an authorized staging inbox for email after the supplied send boundary. Wait up to 10 seconds. Return only delivery state and time.",
            "parameters": {
                "type": "object",
                "properties": {
                    "identity_id": {"type": "string", "description": "Humanless test inbox UUID"},
                    "since_ms": {"type": "integer", "description": "Unix milliseconds recorded just before triggering the email"},
                },
                "required": ["identity_id", "since_ms"],
                "additionalProperties": False,
            },
        },
    )


def handle_options(args, **kwargs):
    from agent.secret_scope import get_secret

    try:
        result = sign_in_options(get_secret("HUMANLESS_API_KEY"), args.get("identity_id"), args.get("origin"))
    except ValueError as exc:
        result = {"error": str(exc)}
    return json.dumps(result)
