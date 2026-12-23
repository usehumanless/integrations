# crewai-humanless

**Identity for AI agents.** [Humanless](https://usehumanless.com/?utm_source=crewai-humanless&utm_medium=readme) tools for CrewAI: email inboxes with parsed OTP codes and magic links, TOTP, authenticator import (QR / otpauth / setup key) and backup codes, so a crew can finish sign-up, login and 2FA on apps you own or are authorized to test. Built like `crewai_tools` tools (`BaseTool` subclasses with `args_schema` and `env_vars`).

```bash
pip install "crewai-humanless>=0.2.0"   # 0.2.0 adds humanless_get_code
export HUMANLESS_API_KEY=hl_live_...   # prefer a scoped per-agent key
```

## Usage

```python
from crewai import Agent, Crew, Task
from crewai_humanless import humanless_tools

qa = Agent(
    role="QA tester",
    goal="Verify the sign-up flow of our staging app",
    backstory="Tests apps this team owns.",
    tools=humanless_tools(),            # all tools, one shared client
)
task = Task(description="Create an inbox, sign up at https://staging.example.com, verify the email.",
            expected_output="The verified account's email address", agent=qa)
Crew(agents=[qa], tasks=[task]).kickoff()
```

Single tools: `HumanlessCreateIdentityTool()`, `HumanlessWaitForCodeTool()`, ... (each reads `HUMANLESS_API_KEY`, or pass `api_key=` / `client=`). API errors are returned as text (`Error <status> <code>: ...`). `use_backup_code` and `store_backup_codes` set `keep_across_turns=False` so recovery codes are not replayed on later turns.

## One tool for every code: `humanless_get_code`

Email OTP, magic link, SMS OTP or authenticator (TOTP) code in one tool and one REST call, so a crew never has to pick between `wait_for_verification_code`, `get_totp_code` and `get_authenticator_code`:

```python
from crewai import Agent
from crewai_humanless import HumanlessGetCodeTool

agent = Agent(role="Portal operator", goal="Log in to the supplier portal", backstory="Runs our own accounts.",
              tools=[HumanlessGetCodeTool()])   # reads HUMANLESS_API_KEY
```

| Argument | Meaning |
|---|---|
| `identity_id` | The connected identity (from the dashboard, `create_verification_identity` or `list_identities`) |
| `channel` | `email`, `sms`, `totp`, or `any` (default: next email or SMS) |
| `timeout_seconds` / `since_unix_ms` | email/SMS: how long to wait (max 300 s); ignore older messages |
| `authenticator_id` / `issuer` | TOTP: pick an imported authenticator instead of the identity's own secret |

Email/SMS calls `GET /v1/identities/{id}/wait`; TOTP calls `GET /v1/identities/{id}/totp`. Returns `OTP: 482913`, `Magic link: ...` or `TOTP code: 123456 (valid for 18 more seconds)`; timeouts and API errors come back as text the agent can act on. It is not in `humanless_tools()` (add it explicitly) so the default toolset keeps matching the MCP server. SMS needs a phone number you own connected in the dashboard; sandbox keys are email/TOTP only.

## Tools

| Tool | What it does |
|---|---|
| `create_verification_identity` | New disposable email inbox and/or TOTP secret (`channels`: `email`, `totp`) |
| `wait_for_verification_code` | Block until the next email arrives; returns the parsed OTP code and/or magic link |
| `get_totp_code` | Current TOTP code (identity secret, or an imported authenticator by `authenticator_id` / `issuer`) |
| `enroll_authenticator` | Import a site's 2FA setup from an `otpauth://` URI, base32 setup key or QR image (base64) |
| `list_authenticators` | Imported authenticators (never secrets) |
| `get_authenticator_code` | Current (and near rollover, next) code of an imported authenticator |
| `store_backup_codes` / `use_backup_code` | Save a site's recovery codes; hand them out one at a time |
| `revoke_authenticator` | Destroy an imported authenticator and its backup codes |
| `delete_verification_identity` | Delete an identity when done |
| `list_identities` | Identities this key can use |

Names and descriptions match the Humanless remote MCP server (`https://api.usehumanless.com/mcp`). Pick a subset with `include=[...]` / `exclude=[...]`. Prefer a scoped per-agent key (`POST /v1/keys` with `scope="identities"`); every call shows up in the account audit log.

**Try it free:** `POST https://api.usehumanless.com/v1/sandbox/keys` mints a 1-hour sandbox key (email/TOTP only, at most 5 identities, only receives mail from the demo app at https://api.usehumanless.com/demo/acme). Each package has a `from_sandbox()` / `sandbox=True` helper. `humanless_tools(sandbox=True)`.

## Use policy

Use Humanless only for apps and accounts you own or are authorized to use or test. Never create bulk or fake accounts, and never use it to bypass someone else's verification.
