// The Humanless half of the template: an API key, a fresh authenticator code, and the demo app's own steps.
// Shared by index.ts (Stagehand + Browserbase) and smoke.ts (same calls over plain HTTP, no browser or LLM).

import { Humanless } from "humanless";

export const BASE = process.env.HUMANLESS_BASE_URL ?? "https://api.usehumanless.com";
export const DEMO_URL = `${BASE}/demo/acme`;
export const SIGNUP_URL =
  "https://app.usehumanless.com/signup?utm_source=browserbase-template&utm_medium=template";

/** HUMANLESS_API_KEY if set, else a free 1-hour sandbox key (it only works with the demo app). */
export async function humanlessClient(): Promise<{ humanless: Humanless; sandbox: boolean }> {
  let apiKey = process.env.HUMANLESS_API_KEY;
  const sandbox = !apiKey;
  if (!apiKey) {
    const res = await fetch(`${BASE}/v1/sandbox/keys?utm_source=browserbase-template`, {
      method: "POST",
      headers: internalHeader(),
    });
    if (!res.ok) throw new Error(`Could not get a Humanless sandbox key: HTTP ${res.status}`);
    apiKey = ((await res.json()) as { key: string }).key;
  }
  return { humanless: new Humanless({ apiKey, baseUrl: BASE }), sandbox };
}

/** Marks Humanless's own test runs (unset for everyone else). */
export function internalHeader(): Record<string, string> {
  const t = process.env.HUMANLESS_INTERNAL_TOKEN;
  return t ? { "X-Humanless-Internal": t } : {};
}

/** The current code, or the next one if it has under 5 s left, so it is still valid when the form posts. */
export async function freshTotp(h: Humanless, identityId: string, authenticatorId: string): Promise<string> {
  const c = await h.getAuthenticatorCode(identityId, authenticatorId);
  if (c.seconds_remaining >= 5) return c.code;
  if (c.next_code) {
    await new Promise((r) => setTimeout(r, (c.seconds_remaining + 1) * 1000));
    return c.next_code;
  }
  await new Promise((r) => setTimeout(r, (c.seconds_remaining + 1) * 1000));
  return (await h.getAuthenticatorCode(identityId, authenticatorId)).code;
}

/** The setup key / otpauth URI a 2FA setup page shows ("can't scan it?"). */
export function parseOtpauthUri(html: string): string | null {
  const m = html.match(/otpauth:\/\/totp\/[^"<\s]+/);
  return m ? m[0].replace(/&amp;/g, "&") : null;
}
