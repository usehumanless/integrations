# humanless-stagehand

Identity for AI agents: [Stagehand](https://github.com/browserbase/stagehand) v4 + [Humanless](https://usehumanless.com/?utm_source=humanless-stagehand&utm_medium=readme)
for sign-up and login flows that need a real inbox, an emailed code or magic link and TOTP 2FA. Stagehand's `act()` / `extract()` drive the page; Humanless supplies the email address and the codes.

## Install

```bash
git clone https://github.com/usehumanless/integrations && cd integrations/browser-agents/stagehand
npm install
```

`humanless-stagehand` isn't on npm yet: import from `./src/index.js` in this folder (it pins
`@browserbasehq/stagehand@4.5.0`, `humanless` and `zod`).

Node 22.18+ (Stagehand 4.5 requirement) and Chrome for local runs. Set `HUMANLESS_API_KEY`, or get a free 1-hour
sandbox key: `curl -X POST 'https://api.usehumanless.com/v1/sandbox/keys?utm_source=gh-integrations&utm_medium=readme&page=/stagehand'` (email/TOTP only; receives mail only from
the demo app).

## How it plugs into Stagehand

Stagehand v4 has no built-in agent loop to register tools on: you compose `act` / `observe` / `extract` in code.
So the integration is a `HumanlessKit` you call between Stagehand steps, plus a ready-made flow. Email addresses and
codes go in through Stagehand **variables**, so the model only sees `%email%` / `%code%`, never the values:

```ts
import { localBrowser, Stagehand } from "@browserbasehq/stagehand";
import { z } from "zod";
import { HumanlessKit } from "./src/index.js"; // "humanless-stagehand" once published

const humanless = new HumanlessKit();                 // HUMANLESS_API_KEY
const browser = await localBrowser.launch();
const stagehand = await Stagehand.create({ browser, model: { modelName: "openai/gpt-5.4-mini", apiKey: process.env.OPENAI_API_KEY } });
const [page] = await browser.context.pages();
try {
  const inbox = await humanless.createInbox();
  await page.goto("https://api.usehumanless.com/demo/acme");
  await stagehand.act("type %email% into the email field", { variables: { email: inbox.email } });
  const since = Date.now();
  await stagehand.act("click the 'Send verification code' button");

  const code = await humanless.waitForEmailCode(inbox.identityId, { since });
  await stagehand.act("type %code% into the verification code field", { variables: { code } });
  await stagehand.act("click the 'Verify email' button");

  const { data } = await stagehand.extract("the otpauth:// URI under the QR code", z.object({ otpauthUri: z.string() }));
  const auth = await humanless.enrollAuthenticator(inbox.identityId, { otpauthUri: data.otpauthUri });
  await stagehand.act("type %code% into the authenticator code field", { variables: { code: auth.code } });
  await stagehand.act("click the 'Turn on 2FA' button");
} finally {
  await humanless.cleanup();                         // deletes every inbox this run created
  await stagehand.close();
  await browser.close();
}
```

The same flow, with navigation waits and a fresh-TOTP guard, is exported as
`signUpWithHumanless(stagehand, page, humanless, { url, steps })` (`ACME_STEPS` are the instructions for the demo; pass
your own for your app).

`HumanlessKit` methods: `createInbox()`, `waitForEmailCode(id, {since, timeoutSeconds})`,
`waitForMagicLink(id, ...)`, `enrollAuthenticator(id, {otpauthUri} | {secret})`, `getAuthenticatorCode(id, authId)`,
`freshAuthenticatorCode(id, authId)`, `deleteInbox(id)`, `cleanup()`; plus `createSandboxKey()`.

These are plain TypeScript helpers, not LLM tools. If you give a model Humanless tools directly (MCP at
`https://api.usehumanless.com/mcp`, or `@usehumanless/ai-tools`), the same operations are called
`create_verification_identity`, `wait_for_verification_code`, `enroll_authenticator`, `get_authenticator_code` and
`delete_verification_identity`.

## Run the example

```bash
npm install
STAGEHAND_MODEL=openai/gpt-5.4-mini OPENAI_API_KEY=... npm run example
BROWSERBASE_API_KEY=... STAGEHAND_MODEL=... npm run example    # browser on Browserbase instead of local Chrome
```

## Tests

```bash
npm test                                   # typed unit tests (mocked Humanless API)
HUMANLESS_LIVE=1 npm test                  # + live: real Stagehand + local Chrome + Humanless sandbox + Acme demo
HUMANLESS_LIVE=1 HUMANLESS_SANDBOX_KEY=hl_live_... npm test   # reuse a sandbox key (5 keys/hour/IP)
npm run typecheck
```

The live test runs `signUpWithHumanless` unchanged through Stagehand's real `act()` / `extract()` pipeline. The LLM is
a deterministic stand-in plugged in through Stagehand's own `model: { generate }` (ClientLLM) hook: it reads the
accessibility tree Stagehand sends and answers in Stagehand's structured-output format, so no model key is needed.

## Publish (not done yet)

```bash
npm run build
npm publish --access public      # npm name: humanless-stagehand (available as of 2026-12-04)
```

## Notes

- Pinned (dev): `@browserbasehq/stagehand@4.5.0`, `humanless@0.1.1`, `zod@4.6.6`, `typescript@7.0.2`, `vitest@5.1.2`.
- The authenticator and sandbox routes are called over REST because `humanless@0.1.1` on npm does not expose them yet.
- An imported authenticator lives only as long as its inbox.
