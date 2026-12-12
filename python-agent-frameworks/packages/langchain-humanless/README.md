# langchain-humanless

**Identity for AI agents.** [Humanless](https://usehumanless.com/?utm_source=langchain-humanless&utm_medium=readme) tools for LangChain and LangGraph agents. Give an agent its own email inbox (OTP codes and magic links parsed for it), TOTP, authenticator import (QR / otpauth / setup key) and backup codes, so it can finish sign-up, login and 2FA on apps you own or are authorized to test.

```bash
pip install -U langchain-humanless
export HUMANLESS_API_KEY=hl_live_...   # prefer a scoped per-agent key
```

## Toolkit

```python
from langchain_humanless import HumanlessToolkit

toolkit = HumanlessToolkit()            # or HumanlessToolkit(api_key="hl_live_...")
tools = toolkit.get_tools()

# LangChain v1 agent
from langchain.agents import create_agent
agent = create_agent(model, tools=tools)   # model: any tool-calling chat model
agent.invoke({"messages": [("user", "Sign up at https://staging.example.com with a fresh inbox and verify the email")]})
```

Individual tools work too:

```python
from langchain_humanless import HumanlessCreateIdentityTool, HumanlessWaitForCodeTool

create = HumanlessCreateIdentityTool()
msg = create.invoke({"name": "create_verification_identity", "args": {"channels": ["email"]}, "id": "1", "type": "tool_call"})
print(msg.content)    # text for the model
print(msg.artifact)   # the API's JSON (identity_id, email, ...)
```

Tools use `response_format="content_and_artifact"`. API errors raise `ToolException` and, because `handle_tool_error=True`, reach the model as an error `ToolMessage` it can act on.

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

**Try it free:** `POST https://api.usehumanless.com/v1/sandbox/keys` mints a 1-hour sandbox key (email/TOTP only, at most 5 identities, only receives mail from the demo app at https://api.usehumanless.com/demo/acme). Each package has a `from_sandbox()` / `sandbox=True` helper. `HumanlessToolkit.from_sandbox()`.

## Use policy

Use Humanless only for apps and accounts you own or are authorized to use or test. Never create bulk or fake accounts, and never use it to bypass someone else's verification.
