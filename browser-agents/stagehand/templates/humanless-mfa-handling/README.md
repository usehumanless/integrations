# Stagehand + Browserbase + Humanless: unattended authenticator-app (TOTP) 2FA

Your Stagehand agent reaches the "enter your authenticator code" screen and stops. This template fills it in
without a person holding a phone: Humanless holds the TOTP secret and returns the current code over REST.

**DRAFT, not yet run against Browserbase.** Needs: `index.ts` helper wiring checked against the `humanless` SDK
(`getAuthenticatorCode`/`enrollAuthenticator` are REST helpers in `../../src/humanless.ts`; swap the two `any` casts for that helper
or SDK methods before upstreaming), and a live run.

## Setup (once per account)
1. Add the account's authenticator to a Humanless identity (setup key or `otpauth://` URI). Dashboard or
   `POST /v1/identities/:id/authenticators`.
2. Put `HUMANLESS_API_KEY`, `HUMANLESS_IDENTITY_ID`, `HUMANLESS_AUTHENTICATOR_ID`, `BROWSERBASE_API_KEY` in `.env`.
3. `pnpm i && pnpm start`.

No Humanless values set: it runs against the public demo app with a free 1-hour sandbox key.

## Notes
- The code goes through `act(..., { variables })`: the model never sees it.
- A code with under 5 s left is skipped for the next one, so it is still valid when the form posts.
- Only for accounts you own or are authorized to use.
- Free tier: https://usehumanless.com/signup?utm_source=browserbase&utm_medium=template&utm_campaign=mfa-handling
