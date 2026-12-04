/**
 * Shared bits for the examples: a Humanless key (yours, or a free 1-hour sandbox key), and a tiny "browser" for the
 * demo Acme sign-up app at https://api.usehumanless.com/demo/acme so the agent has something real to sign up to.
 * Sandbox identities only receive mail from that demo app.
 */
export const HUMANLESS_BASE = process.env.HUMANLESS_BASE_URL ?? "https://api.usehumanless.com";

/** HUMANLESS_API_KEY if set, otherwise mint a sandbox key (5 per hour per address). */
export async function humanlessKey(): Promise<string> {
  if (process.env.HUMANLESS_API_KEY) return process.env.HUMANLESS_API_KEY;
  const res = await fetch(`${HUMANLESS_BASE}/v1/sandbox/keys`, { method: "POST" });
  if (!res.ok) throw new Error(`Could not mint a sandbox key: HTTP ${res.status} ${await res.text()}`);
  return ((await res.json()) as { key: string }).key;
}

export const ACME_STEPS = ["signup", "verify", "2fa"] as const;
export type AcmeStep = (typeof ACME_STEPS)[number];

/** Submits one Acme form and returns the resulting page as plain text. */
export async function submitAcmeForm(step: AcmeStep, email: string, code?: string): Promise<string> {
  const form = new URLSearchParams({ email, ...(code ? { code } : {}) });
  const res = await fetch(`${HUMANLESS_BASE}/demo/acme/${step}`, { method: "POST", body: form });
  const html = await res.text();
  const body = html.replace(/<style[\s\S]*?<\/style>/g, "").replace(/<script[\s\S]*?<\/script>/g, "");
  const text = body
    .replace(/<[^>]+>/g, " ")
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/\s+/g, " ")
    .trim();
  return `HTTP ${res.status}: ${text.slice(0, 1500)}`;
}

export const ACME_TASK =
  "Sign up to the demo Acme app with a new Humanless identity: create an email identity, submit Acme's signup form with its " +
  "email, wait for the verification code and submit it, then enroll the authenticator from the otpauth:// URI Acme shows, " +
  "and submit a current authenticator code to turn on 2FA. Finally delete the identity and report what happened.";

export const INSTRUCTIONS =
  "You test sign-up flows of apps the operator owns or is authorized to test, using Humanless identities. " +
  "Never create accounts in bulk or on apps you are not authorized to test. Always delete identities when finished.";
