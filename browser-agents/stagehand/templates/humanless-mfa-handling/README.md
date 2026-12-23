# Stagehand + Browserbase + Humanless: authenticator-app (TOTP) 2FA, no person in the loop

Browserbase's `mfa-handling` template stops at the 2FA screen and waits for a team member. This one doesn't:
[Humanless](https://usehumanless.com/?utm_source=browserbase-template&utm_medium=template&utm_campaign=mfa-handling)
holds the account's authenticator secret and returns the current code over REST; Stagehand types it in.

- The code goes in through `act(..., { variables })`: the model never sees it.
- A code with under 5 s left is swapped for the next one, so it is still valid when the form posts.
- Only for accounts you own or are authorized to use.

## Try it in 1 minute (no accounts)
```bash
npm install
npm run smoke      # the Humanless half over plain HTTP: no browser, no LLM, no keys
```
Expected:
```
1/4 inbox sbx-…@usehumanless.com
2/4 email code read by Humanless
3/4 authenticator enrolled (Acme (Humanless demo))
4/4 authenticator code accepted: 2FA passed with no person in the loop
```
It uses a free 1-hour sandbox key against the public demo app (`/demo/acme`): sign up, read the email code,
enroll the authenticator the app shows, then pass 2FA with a fresh code.

## The browser run
```bash
cp .env.example .env   # MODEL_API_KEY; BROWSERBASE_API_KEY (unset: local headless Chrome)
npm start
```
Same demo flow, driven by Stagehand: `act` fills the forms, Humanless supplies the email code and the TOTP code.

## Your site
1. Sign up (free tier): https://usehumanless.com/signup?utm_source=browserbase-template&utm_medium=template&utm_campaign=mfa-handling
2. Create an identity and add the site's authenticator once (dashboard, or `POST /v1/identities/:id/authenticators`
   with the setup key or `otpauth://` URI, or the MCP tool `enroll_authenticator`). Note both IDs.
3. In `.env`: `HUMANLESS_API_KEY`, `HUMANLESS_IDENTITY_ID`, `HUMANLESS_AUTHENTICATOR_ID`, `APP_URL`,
   `APP_USERNAME`, `APP_PASSWORD`. Edit `STEPS.login` in `index.ts` to match your sign-in form.
4. `npm start`.

The 2FA step is three lines (`index.ts`):
```ts
const code = await freshTotp(humanless, identityId, authenticatorId); // GET /v1/identities/:id/authenticators/:aid/code
await stagehand.act("type %code% into the authenticator code field", { variables: { code } });
await stagehand.act("click the button that submits the authenticator code");
```
Email or SMS codes instead of an authenticator: see `../humanless-email-login` and
[the docs](https://usehumanless.com/docs?utm_source=browserbase-template&utm_medium=template&utm_campaign=mfa-handling).

## Files
- `index.ts`: Stagehand + Browserbase run (demo, or your site).
- `humanless.ts`: sandbox key, fresh TOTP code, otpauth URI parsing.
- `smoke.ts`: the same Humanless calls without a browser. `npm run check` = typecheck + smoke.
