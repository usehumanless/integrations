// Live: HUMANLESS_LIVE=1 node --test test/live.test.ts. Mints a free sandbox key, creates an inbox, asks the sandbox
// to mail it a verification code, and reads the code back through getOtpFromInbox(email).
import { test } from "node:test";
import assert from "node:assert/strict";
import { DEFAULT_BASE_URL, HumanlessOtp } from "../src/index.ts";

const base = process.env.HUMANLESS_BASE_URL ?? DEFAULT_BASE_URL;
const internal: Record<string, string> = process.env.INTERNAL_TRAFFIC_TOKEN ? { "X-Humanless-Internal": process.env.INTERNAL_TRAFFIC_TOKEN } : {};

test("sandbox: emailed code comes back from getOtpFromInbox(email)", { skip: !process.env.HUMANLESS_LIVE }, async () => {
  const key = (await (await fetch(`${base}/v1/sandbox/keys`, { method: "POST", headers: { accept: "application/json", ...internal } })).json()).key;
  const h = new HumanlessOtp({ apiKey: key, baseUrl: base });
  try {
    const inbox = await h.createInbox();
    const since = Date.now();
    const sent = await fetch(`${base}/v1/identities/${inbox.identityId}/test-code`, { method: "POST", headers: { authorization: `Bearer ${key}`, ...internal } });
    assert.equal(sent.status, 201);
    const otp = await h.getOtpFromInbox(inbox.email, { since, timeoutMs: 60_000 });
    assert.match(otp, /^\d{6}$/);
  } finally {
    await h.cleanup();
  }
});
