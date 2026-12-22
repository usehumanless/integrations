"""Delivery receipts for staging email tests."""
import json
from datetime import datetime
from uuid import UUID

import requests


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
