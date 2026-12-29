/**
 * Live end-to-end test against the real Humanless API with a free 1-hour SANDBOX key and the demo "Acme" app
 * (https://api.usehumanless.com/demo/acme). Skipped unless HUMANLESS_LIVE=1. Uses all three adapters:
 * sign up with an email code, enroll Acme's authenticator 2FA, confirm it with a TOTP code, then delete the identity.
 */
import { describe, expect, it } from "vitest";
import { RunContext } from "@openai/agents";
import { humanlessTools } from "../src/ai-sdk.js";
import { humanlessMastraTools } from "../src/mastra.js";
import { humanlessAgentTools } from "../src/openai-agents.js";

const BASE = process.env.HUMANLESS_BASE_URL ?? "https://api.usehumanless.com";
const live = process.env.HUMANLESS_LIVE === "1";

const unescapeHtml = (s: string) =>
  s.replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&#39;/g, "'");

async function acme(path: string, form: Record<string, string>): Promise<string> {
  const res = await fetch(`${BASE}/demo/acme/${path}`, { method: "POST", body: new URLSearchParams(form) });
  const html = await res.text();
  if (!res.ok) throw new Error(`Acme ${path}: HTTP ${res.status}: ${html.slice(0, 200)}`);
  return html;
}

describe.skipIf(!live)("live: sandbox key + demo Acme app", () => {
  it("signs up, verifies the email code, enrolls and confirms 2FA, then cleans up", { timeout: 180_000 }, async () => {
    // Reuse a sandbox key with HUMANLESS_SANDBOX_KEY (minting is limited to 5 per hour per address).
    let key = process.env.HUMANLESS_SANDBOX_KEY;
    if (!key) {
      const mint = await fetch(`${BASE}/v1/sandbox/keys`, { method: "POST", headers: { accept: "application/json", ...(process.env.INTERNAL_TRAFFIC_TOKEN ? { "X-Humanless-Internal": process.env.INTERNAL_TRAFFIC_TOKEN } : {}) } });
      expect(mint.status, await mint.clone().text()).toBe(201);
      const sb = (await mint.json()) as { key: string; sandbox: boolean };
      expect(sb.sandbox).toBe(true);
      key = sb.key;
    }

    const opts = { apiKey: key, baseUrl: BASE };
    const ai = humanlessTools(opts);
    const mastra = humanlessMastraTools(opts);
    const oa = Object.fromEntries(humanlessAgentTools(opts).map((t) => [t.name, t]));
    const ctx = new RunContext();
    const oaCall = async (name: string, args: Record<string, unknown>) => JSON.parse((await oa[name].invoke(ctx, JSON.stringify(args))) as string);
    const aiOpts = { toolCallId: "live", messages: [], context: {} } as never;

    const created = (await ai.create_verification_identity!.execute!({ channels: ["email"] }, aiOpts)) as Record<string, any>;
    expect(created.ok, JSON.stringify(created)).toBe(true);
    const identityId = created.identity_id as string;
    const email = created.email as string;
    try {
      // 1. Email verification code.
      const since = created.now_ms as number;
      const page1 = await acme("signup", { email });
      expect(page1).toContain("Check your inbox");
      const got = (await ai.wait_for_verification_code!.execute!({ identity_id: identityId, timeout_seconds: 60, since_unix_ms: since }, aiOpts)) as Record<string, any>;
      expect(got.ok, JSON.stringify(got)).toBe(true);
      expect(got.code).toMatch(/^\d{6}$/);

      // 2. Acme shows its authenticator QR code + otpauth URI.
      const page2 = await acme("verify", { email, code: got.code });
      const m = page2.match(/id="otpauth-uri">([^<]+)</);
      expect(m, page2.slice(0, 500)).toBeTruthy();
      const otpauthUri = unescapeHtml(m![1]);

      // 3. Enroll it (Mastra adapter), then read a fresh code (OpenAI Agents adapter) and confirm 2FA.
      const enrolled = (await mastra.enroll_authenticator!.execute!({ identity_id: identityId, otpauth_uri: otpauthUri } as never, {} as never)) as Record<string, any>;
      expect(enrolled.ok, JSON.stringify(enrolled)).toBe(true);
      expect(enrolled.current_code).toMatch(/^\d{6}$/);
      const totp = await oaCall("get_totp_code", { identity_id: identityId, authenticator_id: enrolled.authenticator_id, issuer: null });
      expect(totp.ok, JSON.stringify(totp)).toBe(true);
      const code = totp.seconds_remaining <= 2 && totp.next_code ? totp.next_code : totp.code;
      const page3 = await acme("2fa", { email, code });
      expect(page3).toContain("two-factor authentication turned on");

      // 4. It shows up in list_identities.
      const list = await oaCall("list_identities", { include_ended: null, limit: 10, cursor: null });
      expect(list.ok).toBe(true);
      expect(list.identities.map((i: { identity_id: string }) => i.identity_id)).toContain(identityId);
    } finally {
      const del = await oaCall("delete_verification_identity", { identity_id: identityId });
      expect(del).toMatchObject({ ok: true, status: "deleted" });
    }
  });
});
