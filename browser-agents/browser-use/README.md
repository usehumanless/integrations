# humanless-browser-use

[Humanless](https://usehumanless.com) custom actions for [browser-use](https://github.com/browser-use/browser-use) 1.0.
Your browser agent gets a real email inbox, parsed OTP codes and magic links, and TOTP 2FA (import a site's
authenticator from its QR / `otpauth://` URI / setup key), so it can finish sign-up and login flows on its own.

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
object passed to `Agent(tools=...)`. `HumanlessActions.register(tools)` adds six of them:

| action | what the model gets |
| --- | --- |
| `create_inbox(ttl_seconds?)` | `{identity_id, email, expires_at}` |
| `wait_for_email_code(identity_id, timeout_seconds=90)` | `{code, sender, subject}` (or `{error}` on timeout) |
| `wait_for_magic_link(identity_id, timeout_seconds=90)` | `{url, sender, subject}` |
| `enroll_authenticator(identity_id, otpauth_uri? \| secret?)` | `{authenticator_id, code, seconds_remaining, warning}` |
| `get_authenticator_code(identity_id, authenticator_id)` | `{code, seconds_remaining, next_code?}` |
| `delete_inbox(identity_id)` | `{identity_id, status}` |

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
    await humanless.cleanup()              # deletes every inbox the agent created
```

## Run the example

```bash
uv run python examples/acme_signup.py                      # browser-use's default model (BROWSER_USE_API_KEY)
LLM=openai:<model> OPENAI_API_KEY=... uv run python examples/acme_signup.py
```

Without `HUMANLESS_API_KEY` the example mints a sandbox key. The agent opens the Acme demo app, signs up with a fresh
inbox, waits for the emailed code, reads the `otpauth://` URI on the 2FA page, imports it and types the TOTP code.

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

## Publish (not done yet)

```bash
uv build
uv publish            # PyPI name: humanless-browser-use (available as of 2026-12-04)
```

## Notes

- Requires Python 3.11-3.14 (browser-use 1.0.9). Pinned: `browser-use==1.0.9`, `humanless==0.1.1`, `httpx==0.29.0`.
- The authenticator routes are called over REST directly because the `humanless` 0.1.1 Python SDK does not expose them yet.
- An imported authenticator lives only as long as its inbox: don't leave 2FA on at a site you need to sign in to later.
