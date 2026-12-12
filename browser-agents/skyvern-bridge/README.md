# humanless-skyvern-bridge

Identity for AI agents: a tiny HTTP service that implements [Skyvern](https://github.com/Skyvern-AI/skyvern)'s `totp_url` (2FA / verification
code webhook) contract on top of [Humanless](https://usehumanless.com/?utm_source=humanless-skyvern-bridge&utm_medium=readme). Point a Skyvern task or workflow at it and
Skyvern gets the code emailed to a Humanless inbox, a magic link, or the current code of an authenticator you
imported into Humanless, without you forwarding emails or storing TOTP secrets in Skyvern. For apps you own or are
authorized to test.

> **Use policy.** Use Humanless only for apps and accounts you own or are authorized to use or test. Never create
> bulk or fake accounts, and never use it to get around someone else's verification.

## Skyvern's contract (verified against skyvern 1.0.58 source)

From `skyvern/services/otp_service.py` (`poll_otp_value`, `_get_otp_value_from_url`) and
`skyvern/forge/sdk/core/security.py` (`generate_skyvern_webhook_signature`):

| | |
| --- | --- |
| when | while a run waits for a code: first poll after ~10 s, then every 10 s, for up to 15 min |
| request | `POST <totp_url>`, 30 s timeout, JSON body with any of `task_id`, `workflow_run_id`, `workflow_permanent_id` (compact `json.dumps`; **no `totp_identifier`**) |
| auth headers | `x-skyvern-timestamp` (unix s), `x-skyvern-signature` = hex HMAC-SHA256(raw body, key = your Skyvern API key) |
| answer | `200` + JSON object `{"verification_code": "123456"}`; empty / missing `verification_code` = "not yet, poll again"; strings over 10 chars (e.g. a link) are parsed by Skyvern's LLM step |

Because the body does not say *which* inbox, the bridge takes the Humanless ids from the URL path.

## Routes

| route | serves |
| --- | --- |
| `POST /skyvern/totp/email/{identity_id}` | next code emailed to that inbox (waits up to `BRIDGE_WAIT_SECONDS`, default 20, max 25) |
| `POST /skyvern/totp/email/{identity_id}?kind=link` | next magic link (`?kind=any`: code if the email has one, else the link) |
| `POST /skyvern/totp/authenticator/{identity_id}/{authenticator_id}` | current TOTP of an imported authenticator (waits out the last 3 s of a period) |
| `GET /healthz` | `{"ok": true}` |

Every POST must carry a valid Skyvern signature (checked with `SKYVERN_API_KEY`, timestamps older than 5 min are
rejected); otherwise `401` and Humanless is never called. Humanless errors and "nothing yet" return `200` with
`verification_code: null`, so Skyvern keeps polling instead of failing the run.

## Run it

```bash
uv sync
HUMANLESS_API_KEY=hl_live_... SKYVERN_API_KEY=sk_... uv run humanless-skyvern-bridge     # :8787
# or
docker build -t humanless-skyvern-bridge . && docker run -p 8787:8787 -e HUMANLESS_API_KEY -e SKYVERN_API_KEY humanless-skyvern-bridge
```

| env | |
| --- | --- |
| `HUMANLESS_API_KEY` | required. Prefer a Humanless key scoped to the agent's identities with `read` + `totp` permissions |
| `SKYVERN_API_KEY` | required: verifies Skyvern's signature (`BRIDGE_ALLOW_UNSIGNED=1` only for local testing) |
| `BRIDGE_ALLOWED_IDENTITY_IDS` | optional comma-separated allowlist of Humanless identity ids |
| `BRIDGE_WAIT_SECONDS` | long-poll per Skyvern request (default 20, capped at 25 so we answer inside Skyvern's 30 s timeout) |
| `HOST` / `PORT` | default `0.0.0.0` / `8787` |

Skyvern Cloud rejects private hosts in `totp_url` (`validate_url` -> `is_blocked_host`), so expose the bridge on a
public HTTPS URL (a host, or a tunnel such as Cloudflare Tunnel) when you use Skyvern Cloud.

## Plug it into Skyvern

```python
from humanless import Humanless
from skyvern import Skyvern

with Humanless() as hl:
    inbox = hl.create_identity(["email"])
    run = await Skyvern(api_key=SKYVERN_API_KEY).run_task(
        prompt=f"Sign up with {inbox['email']} and verify the email with the code you are sent.",
        url="https://your-app.example.com/signup",
        totp_url=f"https://bridge.example.com/skyvern/totp/email/{inbox['identity_id']}",
        wait_for_completion=True,
    )
    hl.delete_identity(inbox["identity_id"])
```

Workflows: set the block's / workflow's `totp_verification_url` to the same URL. For login 2FA on an account whose
authenticator you imported into Humanless (`POST /v1/identities/{id}/authenticators` with the `otpauth://` URI or
setup key), use `.../skyvern/totp/authenticator/{identity_id}/{authenticator_id}`.

Full example: [`examples/run_skyvern_task.py`](examples/run_skyvern_task.py)
(`uv run --with skyvern==1.0.58 python examples/run_skyvern_task.py`).

## Tests

```bash
uv run pytest                     # contract tests: requests built and signed exactly like skyvern 1.0.58, Humanless mocked
HUMANLESS_LIVE=1 HUMANLESS_API_KEY=... HUMANLESS_SANDBOX_KEY=... uv run pytest
                                  # live: real Humanless; authenticator path (real key) + email path (sandbox + Acme demo)
```

## Publish (not done yet)

```bash
uv build
uv publish        # PyPI name: humanless-skyvern-bridge (available as of 2026-12-04)
```
