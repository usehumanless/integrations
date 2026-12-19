# humanless-browserless

Drop-in `getOtpFromInbox()` for Browserless's [Log In via Email OTP](https://docs.browserless.io/examples/email-otp)
example. Browserless leaves that function as a stub ("implement with your email provider"); this fills it with
[Humanless](https://usehumanless.com/?utm_source=humanless-browserless&utm_medium=readme): a real inbox the login
code lands in, parsed to the digits, returned to your Playwright / Puppeteer script. Codes sent by SMS to a phone
number you own work the same way (`channel: "sms"`). Zero dependencies (global `fetch`), TypeScript.

> **Use policy.** Use Humanless only for apps and accounts you own or are authorized to use or test. Never create
> bulk or fake accounts, and never use it to get around someone else's verification.

## Install

```bash
npm install humanless-browserless
export HUMANLESS_API_KEY=hl_...   # app.usehumanless.com, or a free 1-hour sandbox key:
# curl -X POST https://api.usehumanless.com/v1/sandbox/keys
```

## Drop it into the Browserless example

Delete the stub, import the real one; the rest of the example is unchanged:

```diff
- async function getOtpFromInbox(email) {
-   throw new Error('Implement getOtpFromInbox() with your email provider');
- }
+ import { getOtpFromInbox } from 'humanless-browserless';
```

```ts
import { chromium } from "playwright-core";
import { getOtpFromInbox } from "humanless-browserless";

const browser = await chromium.connectOverCDP(`wss://production-sfo.browserless.io?token=${process.env.BROWSERLESS_TOKEN}`);
try {
  const page = await browser.contexts()[0]!.newPage();
  await page.goto("https://app.example.com/login", { waitUntil: "networkidle" });
  await page.fill('input[type="email"]', "agent-42@in.usehumanless.com");
  const since = Date.now();                      // only accept a code sent after this click
  await page.click('button[type="submit"]');
  await page.waitForSelector('input[autocomplete="one-time-code"]');
  const otp = await getOtpFromInbox("agent-42@in.usehumanless.com", { since });
  await page.fill('input[autocomplete="one-time-code"]', otp);
  await page.click('button[type="submit"]');
} finally {
  await browser.close();
}
```

Full runnable file: [`examples/email-otp-login.ts`](examples/email-otp-login.ts).

## Which inbox?

The login email must be a Humanless identity's address. `getOtpFromInbox(email)` finds it by:

1. inboxes made by `createInbox()` or mapped with `register(email, identityId)` on a `HumanlessOtp` instance;
2. `{ identityId }` in the options, or `HUMANLESS_IDENTITY_ID` in the environment;
3. listing the identities your key can see (agent-scoped and sandbox keys).

```ts
import { HumanlessOtp } from "humanless-browserless";

const humanless = new HumanlessOtp();            // HUMANLESS_API_KEY
const inbox = await humanless.createInbox();     // sign the test account up with inbox.email
// ... later, at login:
const otp = await humanless.getOtpFromInbox(inbox.email, { since });
await humanless.cleanup();                       // deletes inboxes it created
```

## Options

| option | default | what |
| --- | --- | --- |
| `since` | now − `lookbackMs` | epoch ms; only codes received at/after it. Take `Date.now()` before the click for a race-free wait |
| `lookbackMs` | 120000 | used when `since` is not given, so a code that landed before the OTP field appeared still counts |
| `timeoutMs` | 90000 | total wait; throws `HumanlessOtpError` (status 408) after it |
| `channel` | `"email"` | `"sms"` for a phone number you own connected in Humanless, or `"any"` |
| `identityId` | — | skip the email → identity lookup |

Under the hood: `GET /v1/identities/{id}/wait` long-polls (≤60 s per request) and returns the parsed `code`.
Messages without a code are skipped; messages held for the account owner's approval (HTTP 202) keep waiting.
The authenticator-app (TOTP) case needs no inbox: see the [REST docs](https://usehumanless.com/docs?utm_source=humanless-browserless&utm_medium=readme).

## Tests

```bash
npm test                                  # offline, mocked fetch
HUMANLESS_LIVE=1 npm run test:live        # real API: sandbox key → inbox → test code → getOtpFromInbox
```
