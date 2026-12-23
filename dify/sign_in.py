"""Check saved sign-in metadata without loading a password or browser state."""
import re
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
