// Stagehand + Browserbase + Humanless: log in behind authenticator-app (TOTP) 2FA, unattended. See README.md.

import "dotenv/config";
import { browserbase, Stagehand } from "@browserbasehq/stagehand";
import { Humanless } from "humanless";
import { z } from "zod/v4";

const BASE = process.env.HUMANLESS_BASE_URL ?? "https://api.usehumanless.com";
// Only point this at apps/accounts you own or are authorized to use.
const APP_URL = process.env.APP_URL ?? `${BASE}/demo/acme`;

// Natural-language steps. %code% is a Stagehand variable: filled in locally, never sent to the model.
const STEPS = {
  typeCode: "type %code% into the authenticator code field",
  submitCode: "click the 'Verify' button",
  readResult: "the heading and status message confirming the result",
};

async function key(): Promise<string> {
  if (process.env.HUMANLESS_API_KEY) return process.env.HUMANLESS_API_KEY;
  const res = await fetch(`${BASE}/v1/sandbox/keys`, { method: "POST" });
  if (!res.ok) throw new Error(`Could not get a Humanless sandbox key: HTTP ${res.status}`);
  return ((await res.json()) as { key: string }).key;
}

// A code with >= 5 s left, so it is still valid when the form posts.
async function freshCode(h: Humanless, identityId: string, authenticatorId: string): Promise<string> {
  const rest = (h as any).client ?? h; // see README: uses GET /v1/identities/:id/authenticators/:id/code
  let c = await rest.getAuthenticatorCode(identityId, authenticatorId);
  if (c.secondsRemaining < 5) {
    await new Promise((r) => setTimeout(r, (c.secondsRemaining + 1) * 1000));
    c = await rest.getAuthenticatorCode(identityId, authenticatorId);
  }
  return c.code;
}

async function main() {
  const humanless = new Humanless({ apiKey: await key(), baseUrl: BASE });
  let identityId = process.env.HUMANLESS_IDENTITY_ID;
  let authenticatorId = process.env.HUMANLESS_AUTHENTICATOR_ID;
  const ephemeral = !identityId; // demo mode: create and delete our own identity

  const browser = await browserbase.launch({ apiKey: process.env.BROWSERBASE_API_KEY! });
  const stagehand = await Stagehand.create({
    browser,
    model: { modelName: "google/gemini-2.5-flash" },
    logging: { level: "error" },
  });

  try {
    const page = (await browser.context.pages())[0];
    await page.goto(APP_URL, { waitUntil: "domcontentloaded" });

    if (ephemeral) {
      // Demo only: the demo app shows an otpauth:// URI; import it so the next step is the real login flow.
      identityId = (await humanless.createIdentity({ channels: ["email"], ttl_seconds: 900 })).identity_id;
      await stagehand.act("click the 'Turn on 2FA' link or button");
      const { data } = await stagehand.extract(
        "the otpauth:// URI shown under the authenticator QR code",
        z.object({ otpauthUri: z.string() }),
      );
      const enrolled = await (humanless as any).enrollAuthenticator(identityId, { otpauthUri: data.otpauthUri.trim() });
      authenticatorId = enrolled.authenticatorId;
    }

    // The login step: the site asks for its authenticator code. Humanless returns the current one.
    const code = await freshCode(humanless, identityId!, authenticatorId!);
    await stagehand.act(STEPS.typeCode, { variables: { code } });
    await stagehand.act(STEPS.submitCode);

    try { await page.waitForLoadState("networkidle", 15000); } catch { /* some apps never go idle */ }
    const { data } = await stagehand.extract(STEPS.readResult, z.object({ result: z.string() }));
    console.log("Result:", data.result);
  } finally {
    await stagehand.close().catch(() => {});
    await browser.close().catch(() => {});
    if (ephemeral && identityId) await humanless.deleteIdentity(identityId).catch(() => {});
  }
}

main().catch((e) => { console.error("Error in MFA login:", e); process.exit(1); });
