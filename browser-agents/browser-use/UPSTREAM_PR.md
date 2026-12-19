> **Status (2026-12-19): HELD — do not send yet.**
> - `browser-use/browser-use` contribution guide (`https://docs.browser-use.com/development/contribution-guide`) says
>   "Don't add example files to show off a feature" (`examples/` holds only `simple.py`), and
>   `browser-use.com/templates` is team-curated. Ask maintainers via Discord or GitHub Discussion before opening a PR.
> - **Pre-send checklist (all 3 required before outreach):**
>   1. Dev fixes `templates/humanless/main.py` LLM construction from env.
>   2. Confirm `humanless-browser-use==0.2.0` is published on PyPI (or update `pyproject.toml` dependency).
>   3. QA runs `uv run --env-file .env main.py` end-to-end against `https://api.usehumanless.com/demo/acme` and confirms
>      clean completion.

## Templates grid ask (Discord / GitHub Discussion — founder or approved account) [B8, opp #21]

> Hey team — `browser-use.com/templates` lists an AgentMail template for email OTP, and builders running browser-use
> against enterprise and payer portals keep hitting **authenticator apps (TOTP)** and **SMS 2FA** where email isn't an
> option.
>
> We built a ~45-line `browser-use` 1.0 template that clears TOTP, email OTP/magic links, and SMS (dedicated US number
> or forwarded from a number the user owns, with optional human approval) over MCP via `humanless-browser-use`. With no
> API key set, it mints a free 1-hour sandbox key against our demo app so anyone can test it without an account.
>
> - Template: https://github.com/usehumanless/integrations/tree/main/browser-agents/browser-use/templates/humanless
> - Guide: https://usehumanless.com/guides/browser-use-2fa
>
> Worth adding to the templates grid? Happy to match your template format or open a PR wherever templates live.

---

## PR body (only if maintainers invite a PR; strip any UTM params from copied files)

# Template: clear TOTP, email and SMS 2FA logins via Humanless MCP

## What
Adds `templates/humanless/`, a minimal `browser-use` 1.0 template that connects the
[Humanless MCP server](https://usehumanless.com/docs/mcp) via `humanless-browser-use` (`HumanlessMCP`) so a browser
agent can clear a 2FA screen during login without pausing for a human:

- **Authenticator app (TOTP):** `get_authenticator_code` / `get_totp_code`
- **Email OTP / magic link & SMS:** `wait_for_verification_code` (dedicated US number or forwarded SMS from a number
  the user owns)
- **Optional human approval:** sensitive codes can wait for a tap before returning to the agent

Without `HUMANLESS_API_KEY`, the template mints a free 1-hour sandbox key (`POST https://api.usehumanless.com/v1/sandbox/keys`)
scoped to our demo app (`https://api.usehumanless.com/demo/acme`), so reviewers can run it with no account.

## Why
Email-only inbox templates break on portals that require authenticator apps or SMS. This gives `browser-use` builders
one drop-in MCP template that covers all three 2FA channels on existing logins.

## Verification
- Verified live with `uv run --env-file .env main.py` against `https://api.usehumanless.com/demo/acme` (sandbox key,
  no account). *(Fill in exact command output / browser-use version after QA live run.)*

## Use policy
Humanless is for apps and accounts you own or are authorized to use or test — never for bulk/fake accounts or getting
around verification. Sandbox keys only receive messages from the demo app.
