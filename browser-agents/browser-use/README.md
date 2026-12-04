# humanless-browser-use

Identity for AI agents: [Humanless](https://usehumanless.com) custom actions for
[browser-use](https://github.com/browser-use/browser-use) 1.0. Your browser agent gets a real email inbox, parsed OTP
codes and magic links, and TOTP 2FA (import a site's authenticator from its `otpauth://` URI or setup key), so it can
finish sign-up and login flows on apps you own or are authorized to test.

> **Use policy.** Use Humanless only for apps and accounts you own or are authorized to use or test. Never create
> bulk or fake accounts, and never use it to get around someone else's verification.

## Install

```bash
pip install 'browser-use==1.0.9' 'humanless-browser-use==0.1.0'
# or, from this folder:
uv sync
```

Set `HUMANLESS_API_KEY` (get one at https://api.usehumanless.com/app), or try it free with a 1-hour sandbox key:

```bash
curl -X POST https://api.usehumanless.com/v1/sandbox/keys   # email/TOTP only; receives mail only from the demo app
```

## How it plugs into browser-use

browser-use 1.0 custom tools are plain functions registered with `@tools.action('description')` on a `Tools`
object passed to `Agent(tools=...)`. `HumanlessActions.register(tools)` adds five of them. Names, descriptions and
parameter descriptions are the same as the Humanless MCP server's tools (`https://api.usehumanless.com/mcp`), so an
agent sees the same tools either way:

| action | what the model gets |
| --- | --- |
| `create_verification_identity(channels?, ttl_seconds?, declared_platforms?)` | `{identity_id, email, expires_at, totp_secret?}` |
| `wait_for_verification_code(identity_id, channel="any", timeout_seconds=30, since_unix_ms?)` | `{status: "received", code?, url?, sender, subject, received_at}` or `{status: "timeout", message}` |
| `enroll_authenticator(identity_id, otpauth_uri? \| secret?)` | `{authenticator_id, code, seconds_remaining, warning}` |
| `get_authenticator_code(identity_id, authenticator_id? \| issuer?)` | `{code, seconds_remaining, next_code?}` |
| `delete_verification_identity(identity_id)` | `{identity_id, status}` |

`wait_for_verification_code` returns whatever the next message holds: an OTP code, a magic link (`url`), or both.
Channels are `email` and `totp`; SMS is not exposed (coming soon).

```python
from browser_use import Agent, Browser, Tools
from humanless_browser_use import SYSTEM_HINT, HumanlessActions

humanless = HumanlessActions()            # HUMANLESS_API_KEY
tools = humanless.register(Tools())

agent = Agent(
    "Sign up at https://api.usehumanless.com/demo/acme, verify the email and turn on 2FA.",
    llm="anthropic:<model>",               # or ChatOpenAI(...), ChatBrowserUse(), any Pydantic AI model
    browser=Browser("chromium"),
    tools=tools,
    extend_system_message=SYSTEM_HINT,     # tells the model when to use the actions
)
try:
    history = await agent.run()
finally:
    await humanless.cleanup()              # deletes every identity the agent created
```

## Run the example

```bash
uv run python examples/acme_signup.py                      # browser-use's default model (BROWSER_USE_API_KEY)
LLM=openai:<model> OPENAI_API_KEY=... uv run python examples/acme_signup.py
```

Without `HUMANLESS_API_KEY` the example mints a sandbox key. The agent opens the Acme demo app, signs up with a fresh
identity, waits for the emailed code, reads the `otpauth://` URI on the 2FA page, imports it and types the TOTP code.

## Tests

```bash
uv run pytest                                          # offline: registration + REST calls (mocked)
HUMANLESS_LIVE=1 uv run pytest                         # + live end-to-end (local Chrome + Humanless sandbox)
HUMANLESS_LIVE=1 HUMANLESS_SANDBOX_KEY=hl_live_... uv run pytest   # reuse a sandbox key (5 keys/hour/IP)
```

The live test runs a real `browser_use.Agent` with a real local Chrome against the Acme demo. The model is a scripted
Pydantic AI `FunctionModel` (browser-use 1.0 accepts any Pydantic AI model), so it needs no LLM key: it calls the
Humanless actions through the agent's own tool loop and drives the page through the agent's Python REPL, as an LLM
would.

## Notes

- Requires Python 3.11-3.14 (browser-use 1.0.9). Pinned: `browser-use==1.0.9`, `humanless==0.1.1`, `httpx==0.29.0`.
- The authenticator routes are called over REST directly because the `humanless` 0.1.1 Python SDK does not expose them yet.
- An imported authenticator lives only as long as its identity: don't leave 2FA on at a site you need to sign in to later.
