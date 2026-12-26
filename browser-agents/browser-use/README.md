# humanless-browser-use

Identity for AI agents: [Humanless](https://usehumanless.com/?utm_source=humanless-browser-use&utm_medium=readme) custom actions for
[browser-use](https://github.com/browser-use/browser-use) 1.0. Your browser agent gets a real email inbox, parsed OTP
codes and magic links, and TOTP 2FA (import a site's authenticator from its `otpauth://` URI or setup key), so it can
finish sign-up and login flows on apps you own or are authorized to test.

> **Use policy.** Use Humanless only for apps and accounts you own or are authorized to use or test. Never create
> bulk or fake accounts, and never use it to get around someone else's verification.

## Install

```bash
pip install 'browser-use==1.0.9' 'humanless-browser-use @ git+https://github.com/usehumanless/integrations.git#subdirectory=browser-agents/browser-use'
# or, from this folder:
uv sync
```

Set `HUMANLESS_API_KEY` (get one at https://app.usehumanless.com/?utm_source=humanless-browser-use&utm_medium=readme), or try it free with a 1-hour sandbox key:

```bash
curl -X POST 'https://api.usehumanless.com/v1/sandbox/keys?utm_source=humanless-browser-use&utm_medium=readme'   # email/TOTP only; receives mail only from the demo app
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
Channels are `email`, `sms` (a US number that receives texts; needs credits or an SMS plan) and `totp`.
`get_authenticator_code` with only `identity_id` returns the identity's own TOTP code, or its only active imported
authenticator's.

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

## Over MCP, with Playwright: an agent passes an email-code + TOTP login

Prefer the [Humanless MCP server](https://usehumanless.com/docs?utm_source=humanless-browser-use&utm_medium=readme&utm_campaign=browser-use-mcp)?
browser-use 1.0 has no MCP client of its own (its migration note: "call the MCP server from a plain `@tools.action`
function"), so `HumanlessMCP` does exactly that: it opens one MCP session to `https://api.usehumanless.com/mcp`, reads
`tools/list` and adds every Humanless tool to `Tools` with the server's own name, description and JSON schema. The
agent sees what Claude or Cursor see, and new server tools show up without a package update.

```python
from browser_use import Agent, Browser, Tools
from humanless_browser_use import MCP_HINT, HumanlessMCP, devtools_url

async with HumanlessMCP() as humanless:                  # HUMANLESS_API_KEY; deletes the agent's identities on exit
    tools = humanless.register(Tools())                  # create_verification_identity, wait_for_verification_code,
                                                         # enroll_authenticator, get_authenticator_code, ...
    # Playwright owns Chrome (launch_persistent_context(profile, args=["--remote-debugging-port=0"]))
    agent = Agent(task, llm=..., tools=tools, extend_system_message=MCP_HINT,
                  browser=Browser(cdp_url=await devtools_url(profile), keep_alive=True))
    await agent.run()
    # ...then Playwright (connect_over_cdp) checks the page the agent left: your test decides pass/fail, not the model
```

[`examples/mcp_login.py`](examples/mcp_login.py) runs it end to end on the Acme demo app: the agent signs up, reads the
emailed code, imports the site's authenticator from its QR code URI and types the TOTP code; Playwright then checks the
page says 2FA is on and exits 0 or 1, so it drops into CI.

```bash
uv run playwright install chromium
uv run python examples/mcp_login.py                       # sandbox key if HUMANLESS_API_KEY is unset
LLM=anthropic:<model> ANTHROPIC_API_KEY=... uv run python examples/mcp_login.py
```

For your own app (or one you are authorized to test), set `APP_URL` and edit `TASK`. Sandbox keys only receive the
demo app's mail; [create a free account](https://usehumanless.com/signup?utm_source=gh-integrations&utm_medium=readme&utm_campaign=browser-use-mcp)
for a key that works on your sites.

## Run the example

```bash
uv run python examples/acme_signup.py                      # browser-use's default model (BROWSER_USE_API_KEY)
LLM=openai:<model> OPENAI_API_KEY=... uv run python examples/acme_signup.py
```

Without `HUMANLESS_API_KEY` the example mints a sandbox key. The agent opens the Acme demo app, signs up with a fresh
identity, waits for the emailed code, reads the `otpauth://` URI on the 2FA page, imports it and types the TOTP code.

## Sign in to your own site past 2FA

[`examples/login_2fa.py`](examples/login_2fa.py): the agent signs in, then gets the email/SMS code (or magic link, or
authenticator code) from Humanless and enters it. The password goes in as browser-use `sensitive_data`, typed only on
your site's origin; the model never sees it. `since_unix_ms`, taken from a `now_unix_ms` clock action (not the model's guess), makes sure an older code in the inbox is never used.

```bash
uv run python examples/login_2fa.py      # no keys: free 1-hour sandbox key on the Acme demo app (emailed-code step)
HUMANLESS_API_KEY=hl_live_... HUMANLESS_IDENTITY_ID=<id> APP_URL=https://app.example.com/login \
  SITE_USERNAME=you@example.com SITE_PASSWORD=... uv run python examples/login_2fa.py
```

Login mode needs an identity connected to the account's email, phone or authenticator (once, in the dashboard) and a
real key: sandbox keys only receive the demo app's mail.
[Create a free account](https://usehumanless.com/signup?utm_source=gh-integrations&utm_medium=readme&utm_campaign=browser-use-2fa-login)
for a key that works on your sites.

## Saved logins and sessions

Sign in once, then start later runs already signed in (for your own apps, or apps you have permission to test):

```python
tools = humanless.register(Tools(), saved_logins=True)   # adds save_login and get_login
# before the run: load the saved session into the browser (a Playwright BrowserContext)
restored = await humanless.restore_session(identity_id, "https://app.example.com", context)
# ... agent.run() ... the agent calls save_login(generate_password=true) at sign-up, get_login if asked to sign in
# after the run: save the signed-in session
await humanless.save_session(identity_id, "https://app.example.com", context)
```

browser-use 1.0 has no `storage_state` option, so [`examples/saved_session.py`](examples/saved_session.py) lets
Playwright own the Chrome profile (`launch_persistent_context(..., args=["--remote-debugging-port=0"])`) and hands the
same Chrome to browser-use with `Browser(cdp_url=await devtools_url(profile))`:

```bash
APP_URL=http://localhost:3000 HUMANLESS_API_KEY=hl_live_... uv run --with playwright python examples/saved_session.py
HUMANLESS_IDENTITY_ID=<printed id> APP_URL=http://localhost:3000 uv run --with playwright python examples/saved_session.py
```

Reading a password or session back needs an API key with the `secrets` permission (your account's default keys have
it; agent keys and OAuth apps only when you grant it). Demo sandbox keys can't save logins. Saved logins and sessions
live as long as their identity, at most 24 hours today.

## Tests

```bash
uv run pytest                                          # offline: registration + REST calls (mocked)
HUMANLESS_LIVE=1 uv run pytest                         # + live end-to-end (local Chrome + Humanless sandbox, REST and MCP)
HUMANLESS_LIVE=1 HUMANLESS_SANDBOX_KEY=hl_live_... uv run pytest   # reuse a sandbox key (5 keys/hour/IP)
```

The live test runs a real `browser_use.Agent` with a real local Chrome against the Acme demo. The model is a scripted
Pydantic AI `FunctionModel` (browser-use 1.0 accepts any Pydantic AI model), so it needs no LLM key: it calls the
Humanless actions through the agent's own tool loop and drives the page through the agent's Python REPL, as an LLM
would.

## Notes

- Requires Python 3.11-3.14 (browser-use 1.0.9). Pinned: `browser-use==1.0.9`, `humanless==0.1.1`, `httpx==0.29.0`, `mcp==2.3.0`.
- `HumanlessMCP` returns each tool's structured result as JSON (e.g. `wait_for_verification_code` puts the code under `message.code`, `enroll_authenticator` returns `current_code`); `HumanlessActions` (REST) flattens them to `code`.
- The authenticator and saved-login routes are called over REST directly because the `humanless` 0.1.1 Python SDK does not expose them yet.
- An imported authenticator lives only as long as its identity: don't leave 2FA on at a site you need to sign in to later.
