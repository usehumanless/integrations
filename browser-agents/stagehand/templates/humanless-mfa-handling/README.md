# Stagehand + Browserbase + Humanless: unattended authenticator (TOTP) 2FA

Browserbase's `mfa-handling` template stops at the 2FA screen and waits for a human. When your agent signs into
Availity, Coupa, AWS, Salesforce, or Shopify at 3am, nobody is awake to paste a code into Slack.

[Humanless](https://usehumanless.com/?utm_source=browserbase-template&utm_medium=template) stores the site's
authenticator secret and returns the live 6-digit code over REST or MCP; Stagehand types it in and finishes the login.

- Codes pass through `act(..., { variables })`: the LLM never sees them.
- Codes with under 5 s left wait for the next 30 s window, so slow submits never expire mid-POST.
- Works with Browserbase sessions or local headless Chrome (Node 22.18+).

## Try it in 1 minute (no account needed)

```bash
npm install
npm run smoke      # Humanless flow over plain HTTP: no browser, no LLM, no keys
```

Expected output:
```text
1/4 inbox sbx-…@usehumanless.com
2/4 email code read by Humanless
3/4 authenticator enrolled (Acme (Humanless demo))
4/4 authenticator code accepted: 2FA passed with no person in the loop
```

`smoke` mints a free 1-hour sandbox key against the public demo app (`/demo/acme`), reads the emailed verification
code, enrolls the demo app's authenticator, and passes 2FA with a fresh code. (Unset `HUMANLESS_API_KEY` if set.)

## Run the Stagehand browser flow

```bash
cp .env.example .env
# Set MODEL_API_KEY (default STAGEHAND_MODEL is google/gemini-2.5-flash; for OpenAI set STAGEHAND_MODEL=openai/gpt-4.1-mini).
# Set BROWSERBASE_API_KEY to run on Browserbase, or leave blank for local headless Chrome.
npm start
```

## Point it at your own portal

1. Sign up free (up to 3 persistent authenticators, 25 email/TOTP identities/mo):
   https://app.usehumanless.com/signup?utm_source=browserbase-template&utm_medium=template
2. Create an identity and connect the site's authenticator once — in the dashboard, via a **client setup link** (your
   customer scans/uploads their portal QR code without sharing secrets with your team), via
   `POST /v1/identities/:id/authenticators`, or via MCP (`enroll_authenticator`). Save `identity_id` and
   `authenticator_id`.
3. Set `HUMANLESS_API_KEY`, `HUMANLESS_IDENTITY_ID`, `HUMANLESS_AUTHENTICATOR_ID`, `APP_URL`, `APP_USERNAME`, and
   `APP_PASSWORD` in `.env`, and adjust `STEPS.login` in `index.ts` for your sign-in form.
4. Run `npm start`.

The 2FA step in `index.ts` is three lines (use `getAuthenticatorCode(identityId, authenticatorId)`, not bare `/totp`,
so you always read the imported authenticator):

```ts
const code = await freshTotp(humanless, identityId, authenticatorId); // GET /v1/identities/:id/authenticators/:aid/code
await stagehand.act("type %code% into the authenticator code field", { variables: { code } });
await stagehand.act("click the button that submits the authenticator code");
```

**Email OTP, SMS codes, approvals, or MCP:** dedicated US SMS numbers ($5/30d), own-number forwarding (Twilio/Telnyx),
optional per-code human approvals, and MCP (`https://api.usehumanless.com/mcp`) are covered in the
[Stagehand 2FA guide](https://usehumanless.com/guides/stagehand-2fa?utm_source=browserbase-template&utm_medium=template).

**Want it live on your hardest portal in 48 hours?** Email `founder@usehumanless.com` — live in 48 hours or you don't
pay, then $1,500/mo.

## Files

- `index.ts`: Stagehand + Browserbase run (demo app by default, or your own portal via `.env`).
- `humanless.ts`: sandbox key mint, fresh TOTP guard, `otpauth://` parser.
- `smoke.ts`: same Humanless calls without a browser. `npm run check` runs `tsc` + `smoke`.

## Use policy

Use Humanless on accounts you own or are authorized to access; no bulk/fake sign-ups or bypassing verification
controls. See [Terms](https://usehumanless.com/terms).
