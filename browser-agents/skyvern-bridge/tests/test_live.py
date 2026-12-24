"""Live: the bridge against the real Humanless API, called exactly the way Skyvern calls a totp_url.

HUMANLESS_LIVE=1 and either:
* HUMANLESS_SANDBOX_KEY (or a freshly minted sandbox key): email path, with the Acme demo app sending the code;
* HUMANLESS_API_KEY: authenticator path (imports a throwaway TOTP secret, checks the code, deletes the identity).
"""

import base64
import hashlib
import hmac
import os
import re
import secrets
import struct
import time

import httpx
import pytest
from starlette.testclient import TestClient

from humanless_skyvern_bridge import BridgeConfig, create_app
from tests.test_contract import SKYVERN_KEY, skyvern_post, skyvern_reads

API = os.environ.get("HUMANLESS_BASE_URL", "https://api.usehumanless.com")
# Marks our own runs so they don't count as outside sandbox traffic.
INTERNAL = {"X-Humanless-Internal": os.environ["INTERNAL_TRAFFIC_TOKEN"]} if os.environ.get("INTERNAL_TRAFFIC_TOKEN") else {}
pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(os.environ.get("HUMANLESS_LIVE") != "1", reason="set HUMANLESS_LIVE=1"),
]


def totp(secret_b32: str, t: float, step: int = 30, digits: int = 6) -> str:
    key = base64.b32decode(secret_b32)
    mac = hmac.new(key, struct.pack(">Q", int(t // step)), hashlib.sha1).digest()
    o = mac[-1] & 0x0F
    return str((struct.unpack(">I", mac[o:o + 4])[0] & 0x7FFFFFFF) % 10**digits).zfill(digits)


def bridge(api_key: str) -> TestClient:
    return TestClient(create_app(BridgeConfig(humanless_api_key=api_key, skyvern_api_key=SKYVERN_KEY, wait_seconds=20)))


@pytest.mark.skipif(not os.environ.get("HUMANLESS_API_KEY"), reason="needs HUMANLESS_API_KEY")
def test_authenticator_route_serves_the_right_totp():
    key = os.environ["HUMANLESS_API_KEY"]
    h = {"authorization": f"Bearer {key}"}
    secret = base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")
    with httpx.Client(base_url=API, headers=h, timeout=30) as hl:
        idn = hl.post("/v1/identities", json={"channels": ["email"], "ttl_seconds": 600}).raise_for_status().json()
        try:
            au = hl.post(f"/v1/identities/{idn['identity_id']}/authenticators",
                         json={"secret": secret, "issuer": "bridge-live-test"}).raise_for_status().json()
            res = skyvern_post(bridge(key), f"/skyvern/totp/authenticator/{idn['identity_id']}/{au['authenticator_id']}",
                               {"task_id": "tsk_live"})
            now = time.time()
            assert skyvern_reads(res) in {totp(secret, now), totp(secret, now - 30)}
        finally:
            hl.delete(f"/v1/identities/{idn['identity_id']}")


def test_email_route_serves_the_code_the_demo_app_sent():
    key = os.environ.get("HUMANLESS_SANDBOX_KEY") or httpx.post(f"{API}/v1/sandbox/keys", headers=INTERNAL).raise_for_status().json()["key"]
    h = {"authorization": f"Bearer {key}"}
    with httpx.Client(base_url=API, headers=h, timeout=30) as hl:
        idn = hl.post("/v1/identities", json={"channels": ["email"]}).raise_for_status().json()
        try:
            client = bridge(key)
            # nothing sent yet: Skyvern is told to poll again
            # (wait_seconds 20 would make this slow, so use a short-wait bridge for this one call)
            quick = TestClient(create_app(BridgeConfig(humanless_api_key=key, skyvern_api_key=SKYVERN_KEY, wait_seconds=1)))
            assert skyvern_reads(skyvern_post(quick, f"/skyvern/totp/email/{idn['identity_id']}", {"task_id": "t"})) is None
            # the "site" (Acme demo) sends the code, as it would while Skyvern fills the sign-up form
            page = httpx.post(f"{API}/demo/acme/signup", data={"email": idn["email"]}, timeout=30)
            assert "Check your inbox" in page.text
            code = skyvern_reads(skyvern_post(client, f"/skyvern/totp/email/{idn['identity_id']}", {"task_id": "tsk_live"}))
            assert code and re.fullmatch(r"\d{6}", code)
            verified = httpx.post(f"{API}/demo/acme/verify", data={"email": idn["email"], "code": code}, timeout=30)
            assert "Email verified" in verified.text
        finally:
            hl.delete(f"/v1/identities/{idn['identity_id']}")
