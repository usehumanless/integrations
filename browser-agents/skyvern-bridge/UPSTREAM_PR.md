> **Status (2026-12-04): not opened.** Skyvern's CONTRIBUTING.md says enhancement suggestions, "including
> completely new features", are tracked as GitHub issues, so the first step is an issue proposing the docs page; open
> the PR only if maintainers agree. Its Legal Notice also asks contributors to confirm they authored 100% of the
> content.

# PR: Skyvern docs — Integrations: "Humanless (2FA / verification codes via totp_url)"

**Target:** `Skyvern-AI/skyvern` → `docs/integrations/humanless.mdx` (+ link from the 2FA / TOTP page)

## What
Docs for using [Humanless](https://usehumanless.com) as the code source behind Skyvern's `totp_url`
(`totp_verification_url`). A small open-source bridge (`humanless-skyvern-bridge`, Starlette, Docker image) implements
the contract:

- `POST /skyvern/totp/email/{identity_id}` → `{"verification_code": "<code>"}` from a Humanless inbox
  (`?kind=link` for magic links)
- `POST /skyvern/totp/authenticator/{identity_id}/{authenticator_id}` → the current TOTP of an authenticator imported
  into Humanless
- Verifies `x-skyvern-signature` (HMAC-SHA256 of the body with the Skyvern API key) + `x-skyvern-timestamp`
- Answers inside Skyvern's 30 s request timeout; "nothing yet" is `200` with an empty `verification_code` so polling
  continues

```python
await skyvern.run_task(
    prompt="Sign up with <inbox email> and verify the email",
    url="https://your-app.example.com/signup",
    totp_url=f"https://bridge.example.com/skyvern/totp/email/{identity_id}",
)
```

## Why
Users currently forward emails or paste TOTP secrets into Skyvern. Humanless gives each run its own inbox and keeps
authenticator secrets encrypted on its side, with per-agent scoped keys and an audit log.

## Testing
Contract tests build and sign requests exactly like `otp_service._get_otp_value_from_url` (skyvern 1.0.58) and parse
responses with Skyvern's acceptance rules; live tests run against the real Humanless API and a demo app.

## Responsible use
Only for apps/accounts you own or are authorized to use or test; never bulk/fake accounts or bypassing others'
verification.
