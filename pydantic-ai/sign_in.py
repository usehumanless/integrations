"""Pydantic AI tool for one operator-selected identity and HTTPS origin."""
import os
import re
from uuid import UUID

from pydantic_ai import Agent
from humanless import Humanless


def make_sign_in_check(identity_id: str, origin: str):
    identity = str(UUID(identity_id))
    if not re.fullmatch(r"https://[a-zA-Z0-9.-]+(?::[0-9]{1,5})?/?", origin):
        raise ValueError("Expected an HTTPS origin without credentials, query or path")
    site = origin.lower().rstrip("/").removesuffix(":443")

    def check_sign_in() -> dict:
        """Check stored sign-in options for the approved portal. A session may be revoked."""
        try:
            with Humanless(base_url="https://api.usehumanless.com", http_timeout=10) as client:
                sessions = client.list_sessions(identity)
                logins = client.list_logins(identity)
                return {
                    "status": "checked",
                    "has_session": any(row["origin"] == site for row in sessions),
                    "has_login": any(row["origin"] == site for row in logins),
                }
        except Exception:
            # Do not put SDK exceptions or HTTP payloads in the model context.
            return {"status": "unavailable"}

    return check_sign_in


def build_agent(model) -> Agent:
    check = make_sign_in_check(os.environ["HUMANLESS_IDENTITY_ID"], os.environ["PORTAL_ORIGIN"])
    return Agent(
        model,
        tools=[check],
        instructions=(
            "Check sign-in options before scheduling the export. "
            "Report only the available options. A stored session may have expired at the portal. "
            "If unavailable or no options exist, stop and request owner review."
        ),
    )


if __name__ == "__main__":
    # Local preflight only. No model or token spend.
    print(make_sign_in_check(os.environ["HUMANLESS_IDENTITY_ID"], os.environ["PORTAL_ORIGIN"])())
