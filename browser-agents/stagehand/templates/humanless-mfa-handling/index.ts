// Stagehand + Browserbase + Humanless: get past authenticator-app (TOTP) 2FA with no person holding a phone.
// See README.md. `npm run smoke` checks the Humanless half first, without a browser or LLM.

import "dotenv/config";
import { browserbase, localBrowser, type ModelName, Stagehand } from "@browserbasehq/stagehand";
import { z } from "zod/v4";
import { DEMO_URL, freshTotp, humanlessClient, parseOtpauthUri, SIGNUP_URL } from "./humanless.js";

// Your own account: an identity with the site's authenticator already enrolled in Humanless (README, "Your site").
// Only point this at accounts you own or are authorized to use.
const APP_URL = process.env.APP_URL;
const IDENTITY_ID = process.env.HUMANLESS_IDENTITY_ID;
const AUTHENTICATOR_ID = process.env.HUMANLESS_AUTHENTICATOR_ID;

// Natural-language steps. %name% values are Stagehand variables: filled in locally, never sent to the model.
const STEPS = {
  // Your site: what gets you to the "enter your authenticator code" screen.
  login: [
    "type %username% into the username or email field",
    "type %password% into the password field",
    "click the sign-in button",
  ],
  // The 2FA screen (same on your site and the demo).
  typeCode: "type %code% into the authenticator code field",
  submitCode: "click the button that submits the authenticator code",
  readResult: "the page heading and any status message after signing in",
  // Demo app only: sign up, verify the email, then turn on 2FA.
  demoEmail: "type %email% into the work email field",
  demoSend: "click the 'Send verification code' button",
  demoEmailCode: "type %code% into the verification code field",
  demoVerify: "click the 'Verify email' button",
};

async function main() {
  const own = Boolean(APP_URL && IDENTITY_ID && AUTHENTICATOR_ID);
  const { humanless, sandbox } = await humanlessClient();
  if (!own && !sandbox) throw new Error("Set APP_URL, HUMANLESS_IDENTITY_ID and HUMANLESS_AUTHENTICATOR_ID, or unset HUMANLESS_API_KEY for the demo");

  const browser = process.env.BROWSERBASE_API_KEY
    ? await browserbase.launch({ apiKey: process.env.BROWSERBASE_API_KEY })
    : await localBrowser.launch({ headless: true });
  const stagehand = await Stagehand.create({
    browser,
    model: { modelName: (process.env.STAGEHAND_MODEL ?? "google/gemini-2.5-flash") as ModelName, apiKey: process.env.MODEL_API_KEY },
    logging: { level: "error" },
  });
  if (browser.sessionId) console.log(`Browserbase session: https://browserbase.com/sessions/${browser.sessionId}`);

  let identityId = IDENTITY_ID;
  let authenticatorId = AUTHENTICATOR_ID;
  try {
    const page = (await browser.context.pages())[0];

    if (own) {
      await page.goto(APP_URL!, { waitUntil: "domcontentloaded" });
      const variables = { username: process.env.APP_USERNAME ?? "", password: process.env.APP_PASSWORD ?? "" };
      for (const step of STEPS.login) await stagehand.act(step, { variables });
    } else {
      // Demo: a throwaway sandbox inbox signs up to Acme and turns on 2FA, so the TOTP step below is real.
      const identity = await humanless.createIdentity({ channels: ["email"], ttl_seconds: 900 });
      identityId = identity.identity_id;
      console.log(`Demo inbox ${identity.email}`);
      await page.goto(DEMO_URL, { waitUntil: "domcontentloaded" });
      await stagehand.act(STEPS.demoEmail, { variables: { email: identity.email! } });
      const since = Date.now();
      await stagehand.act(STEPS.demoSend);
      const msg = await humanless.waitForCode({ identityId, channel: "email", since, timeout: 60 });
      await stagehand.act(STEPS.demoEmailCode, { variables: { code: msg.code ?? "" } });
      await stagehand.act(STEPS.demoVerify);
      await page.waitForSelector("#otpauth-uri");
      const otpauthUri = parseOtpauthUri(String(await page.evaluate("document.documentElement.outerHTML")));
      if (!otpauthUri) throw new Error("The 2FA setup page showed no otpauth:// URI");
      authenticatorId = (await humanless.enrollAuthenticator(identityId, { otpauthUri })).authenticator_id;
      console.log("Authenticator enrolled in Humanless");
    }

    // The 2FA step: Humanless returns the current authenticator code; Stagehand types it.
    const code = await freshTotp(humanless, identityId!, authenticatorId!);
    await stagehand.act(STEPS.typeCode, { variables: { code } });
    await stagehand.act(STEPS.submitCode);

    try { await page.waitForLoadState("networkidle", 15000); } catch { /* some apps never go idle */ }
    const result = (await stagehand.extract(STEPS.readResult, z.object({ result: z.string() }))) as { result?: string };
    console.log("Result:", result.result ?? JSON.stringify(result));
    if (!own) console.log(`Now your own accounts: ${SIGNUP_URL}`);
  } finally {
    await stagehand.close().catch(() => {});
    await browser.close().catch(() => {});
    if (!own && identityId) await humanless.deleteIdentity(identityId).catch(() => {});
  }
}

main().catch((e) => { console.error("MFA login failed:", e instanceof Error ? e.message : e); process.exit(1); });
