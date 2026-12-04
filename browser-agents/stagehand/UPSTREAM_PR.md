> **Status (2026-12-04): opened as https://github.com/browserbase/templates/pull/113** with a smaller template,
> `typescript/humanless-email-login` (email OTP and magic-link sign-in, no 2FA). Its source is in
> [`templates/humanless-email-login`](templates/humanless-email-login).

# PR: browserbase/templates — "Stagehand + Humanless: sign-up with email OTP and TOTP 2FA" (TypeScript)

**Target:** `browserbase/templates` → new template `typescript/humanless-signup-2fa`

## What
A Stagehand v4 template that completes a full sign-up: types a fresh [Humanless](https://usehumanless.com) email
address, waits for the emailed verification code, reads the 2FA `otpauth://` URI with `extract()`, imports it into
Humanless and types the TOTP code. Works with a local browser or Browserbase (`browserbase.launch`).

- Codes and the email address go through `act(..., { variables })`, so the LLM never sees them.
- Race-free waits (`since` taken before the click that sends the code), navigation waits after each submit, and a
  fresh-TOTP guard near the end of a 30 s period.
- Cleans up every inbox it created in `finally`.

Runs out of the box against a public demo app (`https://api.usehumanless.com/demo/acme`) with a free 1-hour sandbox
key (`POST https://api.usehumanless.com/v1/sandbox/keys`), no account needed.

## Testing
- Unit tests for the Humanless helper (mocked API) + `tsc --noEmit`.
- Live test: the template's flow, unchanged, through Stagehand's real `act()`/`extract()` pipeline with local Chrome
  against the demo; the LLM is a deterministic `model: { generate }` ClientLLM, so CI needs no model key.

## Responsible use
README: only for apps/accounts you own or are authorized to test; never bulk/fake accounts or bypassing others'
verification. Sandbox keys only receive mail from the demo app.
