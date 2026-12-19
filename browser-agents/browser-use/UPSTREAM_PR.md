> **Status (2026-12-04): not opened.** browser-use's contribution guide
> (https://docs.browser-use.com/development/contribution-guide) and its AGENTS.md say "Don't add example files to show
> off a feature", and its `examples/` folder now holds only `simple.py`. Its docs integrations pages
> (browser-use/sdk) are written by the browser-use team. Ask the maintainers (GitHub issue or Discord) whether they
> want a third-party integration page before opening anything.

# PR: browser-use examples — sign-up with email OTP + TOTP 2FA via Humanless custom actions

**Target:** `browser-use/browser-use` → `examples/custom-functions/humanless_signup.py` (or the templates list)

## What
An example that registers [Humanless](https://usehumanless.com) as browser-use 1.0 custom actions
(`@tools.action(...)` on `Tools`) so the agent can finish a sign-up on its own:

- `create_verification_identity` → a real email address for the sign-up form
- `wait_for_verification_code` → the parsed OTP code and/or magic link, push-based (no inbox scraping)
- `enroll_authenticator` → imports the site's 2FA from the `otpauth://` URI or setup key and returns the TOTP code
- `get_authenticator_code`, `delete_verification_identity`

Names and descriptions match the Humanless MCP server's tools.

It runs against a public demo app (`https://api.usehumanless.com/demo/acme`) with a free 1-hour sandbox key
(`POST https://api.usehumanless.com/v1/sandbox/keys`, no sign-up), so reviewers can try it without an account.

## Why
Email verification and authenticator 2FA are the most common place a browser agent stops and asks a human. This shows
the 1.0 custom-action pattern on a realistic multi-step flow (form → emailed code → QR 2FA).

## Testing
- Offline: actions register on `Tools`; JSON schemas come from the function signatures.
- Live: a real `Agent` + local Chrome + sandbox completes sign-up, email verification and 2FA. The model is a scripted
  Pydantic AI `FunctionModel`, so CI needs no LLM key.

## Responsible use
The example and README state that Humanless is only for apps/accounts you own or are authorized to test, never for
bulk/fake accounts or bypassing others' verification. Sandbox keys can only receive mail from the demo app.

---

## Templates grid ask (2026-12-19, not sent) [B8, opp #21]

browser-use.com/templates is team-curated (it lists an AgentMail template; no PR path found). Ask via GitHub issue or
Discord, from the founder or an approved account:

> Hi, we make Humanless (usehumanless.com): authenticator (TOTP), email and SMS codes for agents over MCP, so a login
> doesn't stop at the 2FA screen. You list an AgentMail template for email OTP; we'd like to add one that also covers
> TOTP and SMS. It's a ~45-line `main.py` on browser-use 1.0.9 using our MCP bridge (`humanless-browser-use`), with a
> free sandbox key for the demo app. Source: `templates/humanless/` in github.com/usehumanless/integrations. Want it
> in the grid? Happy to match your template format.

Status: template written; **not run live** (no uv/browser on the agents box). SMS needs a paid plan; the free key covers email + TOTP.
