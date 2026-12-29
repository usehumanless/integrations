// `npm run smoke`: the same Humanless calls as index.ts, against the demo app over plain HTTP.
// No browser, no LLM, no Browserbase key, no Humanless account: proves the 2FA half works before you wire Stagehand.

import { BASE, DEMO_URL, freshTotp, humanlessClient, internalHeader, parseOtpauthUri, SIGNUP_URL } from "./humanless.js";

async function post(path: string, fields: Record<string, string>): Promise<string> {
  const res = await fetch(`${DEMO_URL}${path}`, {
    method: "POST",
    headers: { "content-type": "application/x-www-form-urlencoded", ...internalHeader() },
    body: new URLSearchParams(fields),
  });
  if (!res.ok) throw new Error(`POST ${path}: HTTP ${res.status}`);
  return res.text();
}

async function main() {
  const { humanless, sandbox } = await humanlessClient();
  if (!sandbox) throw new Error("smoke.ts runs on a sandbox key: unset HUMANLESS_API_KEY");
  const identity = await humanless.createIdentity({ channels: ["email"], ttl_seconds: 900 });
  console.log(`1/4 inbox ${identity.email}`);
  try {
    const since = Date.now();
    await post("/signup", { email: identity.email! });
    const msg = await humanless.waitForCode({ identityId: identity.identity_id, channel: "email", since, timeout: 60 });
    if (!msg.code) throw new Error("no code in the verification email");
    console.log("2/4 email code read by Humanless");

    const setup = await post("/verify", { email: identity.email!, code: msg.code });
    const otpauthUri = parseOtpauthUri(setup);
    if (!otpauthUri) throw new Error("2FA setup page showed no otpauth:// URI");
    const auth = await humanless.enrollAuthenticator(identity.identity_id, { otpauthUri });
    console.log(`3/4 authenticator enrolled (${auth.issuer ?? "no issuer"})`);

    const code = await freshTotp(humanless, identity.identity_id, auth.authenticator_id);
    const done = await post("/2fa", { email: identity.email!, code });
    if (!done.includes("two-factor authentication turned on")) throw new Error("the demo app did not accept the authenticator code");
    console.log("4/4 authenticator code accepted: 2FA passed with no person in the loop");
    console.log(`OK against ${BASE}. Your own accounts: ${SIGNUP_URL}`);
  } finally {
    await humanless.deleteIdentity(identity.identity_id).catch(() => {});
  }
}

main().catch((e) => {
  console.error("Smoke run failed:", e instanceof Error ? e.message : e);
  process.exit(1);
});
