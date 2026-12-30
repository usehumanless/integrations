/**
 * A small Humanless helper for Stagehand flows: inboxes, parsed email codes / magic links, and TOTP authenticators.
 * Uses the official `humanless` SDK for identities and waits, and the REST API directly for the authenticator and
 * sandbox routes (not in humanless@0.1.1 yet).
 *
 * Use Humanless only for apps and accounts you own or are authorized to use or test.
 */
import { Humanless, HumanlessError } from "humanless";

export const DEFAULT_BASE_URL = "https://api.usehumanless.com";

export interface Inbox {
  identityId: string;
  email: string;
  expiresAt: string;
}

export interface EnrolledAuthenticator {
  authenticatorId: string;
  code: string;
  secondsRemaining: number;
  warning?: string;
}

export interface AuthenticatorCode {
  code: string;
  secondsRemaining: number;
  nextCode?: string;
}

export interface HumanlessKitOptions {
  apiKey?: string;
  baseUrl?: string;
  /** Inbox lifetime in seconds (default 3600). */
  ttlSeconds?: number;
  fetch?: typeof fetch;
}

function normalize(u: string): string {
  return u.replace(/\/+$/, "").replace(/\/v1$/i, "");
}

async function parse<T>(res: Response): Promise<T> {
  const text = await res.text();
  let json: any = null;
  try {
    json = text ? JSON.parse(text) : null;
  } catch {
    /* non-JSON */
  }
  if (!res.ok) {
    throw new HumanlessError(res.status, json?.error?.code ?? `http_${res.status}`, json?.error?.message ?? text.slice(0, 200));
  }
  return json as T;
}

/**
 * POST /v1/sandbox/keys: a free 1-hour demo key (email/TOTP only, receives mail only from the Acme demo app).
 * Tagged with utm_source/utm_medium (and page, when given) so the key and a later claim are attributed to this package.
 */
export async function createSandboxKey(
  opts: { baseUrl?: string; fetch?: typeof fetch; utmSource?: string; utmMedium?: string; page?: string } = {},
): Promise<{ key: string; expires_at: string }> {
  const f = opts.fetch ?? fetch;
  const base = normalize(opts.baseUrl ?? process.env.HUMANLESS_BASE_URL ?? DEFAULT_BASE_URL);
  return parse(
    await f(`${base}/v1/sandbox/keys`, {
      method: "POST",
      headers: { accept: "application/json", "content-type": "application/json" },
      body: JSON.stringify({
        utm_source: opts.utmSource ?? "humanless-stagehand",
        utm_medium: opts.utmMedium ?? "package",
        ...(opts.page ? { page: opts.page } : {}),
      }),
    }),
  );
}

export class HumanlessKit {
  readonly client: Humanless;
  readonly baseUrl: string;
  /** Inboxes this kit created and has not deleted yet (cleanup() deletes them). */
  readonly created: string[] = [];
  readonly #apiKey: string;
  readonly #fetch: typeof fetch;
  readonly #ttl: number;

  constructor(opts: HumanlessKitOptions = {}) {
    const apiKey = opts.apiKey ?? process.env.HUMANLESS_API_KEY;
    if (!apiKey) throw new Error("HumanlessKit: pass apiKey or set HUMANLESS_API_KEY");
    this.#apiKey = apiKey;
    this.#fetch = opts.fetch ?? fetch;
    this.#ttl = opts.ttlSeconds ?? 3600;
    this.baseUrl = normalize(opts.baseUrl ?? process.env.HUMANLESS_BASE_URL ?? DEFAULT_BASE_URL);
    this.client = new Humanless({ apiKey, baseUrl: this.baseUrl, fetch: this.#fetch });
  }

  async #rest<T>(method: string, path: string, body?: unknown): Promise<T> {
    return parse<T>(
      await this.#fetch(`${this.baseUrl}${path}`, {
        method,
        headers: {
          authorization: `Bearer ${this.#apiKey}`,
          accept: "application/json",
          ...(body !== undefined ? { "content-type": "application/json" } : {}),
        },
        body: body !== undefined ? JSON.stringify(body) : undefined,
      }),
    );
  }

  async createInbox(): Promise<Inbox> {
    const id = await this.client.createIdentity({ channels: ["email"], ttl_seconds: this.#ttl });
    this.created.push(id.identity_id);
    return { identityId: id.identity_id, email: id.email!, expiresAt: id.expires_at };
  }

  /** Pass `since: Date.now()` taken just before the click that sends the code to make the wait race-free. */
  async waitForEmailCode(identityId: string, opts: { since?: number; timeoutSeconds?: number } = {}): Promise<string> {
    const m = await this.client.waitForCode({ identityId, channel: "email", since: opts.since, timeout: opts.timeoutSeconds ?? 90 });
    return m.code;
  }

  async waitForMagicLink(identityId: string, opts: { since?: number; timeoutSeconds?: number } = {}): Promise<string> {
    const m = await this.client.waitForLink({ identityId, channel: "email", since: opts.since, timeout: opts.timeoutSeconds ?? 90 });
    return m.url;
  }

  /** Import a site's 2FA authenticator from its otpauth:// URI or base32 setup key; returns the current code. */
  async enrollAuthenticator(identityId: string, source: { otpauthUri: string } | { secret: string }): Promise<EnrolledAuthenticator> {
    const body = "otpauthUri" in source ? { otpauth_uri: source.otpauthUri } : { secret: source.secret };
    const r = await this.#rest<any>("POST", `/v1/identities/${encodeURIComponent(identityId)}/authenticators`, body);
    return { authenticatorId: r.authenticator_id, code: r.current_code, secondsRemaining: r.seconds_remaining, warning: r.warning };
  }

  async getAuthenticatorCode(identityId: string, authenticatorId: string): Promise<AuthenticatorCode> {
    const r = await this.#rest<any>(
      "GET",
      `/v1/identities/${encodeURIComponent(identityId)}/authenticators/${encodeURIComponent(authenticatorId)}/code`,
    );
    return { code: r.code, secondsRemaining: r.seconds_remaining, nextCode: r.next_code };
  }

  /** A code with at least `minSeconds` left, so it is still valid when the form posts (waits out a short period). */
  async freshAuthenticatorCode(identityId: string, authenticatorId: string, minSeconds = 5): Promise<string> {
    let c = await this.getAuthenticatorCode(identityId, authenticatorId);
    if (c.secondsRemaining < minSeconds) {
      await new Promise((r) => setTimeout(r, (c.secondsRemaining + 1) * 1000));
      c = await this.getAuthenticatorCode(identityId, authenticatorId);
    }
    return c.code;
  }

  async deleteInbox(identityId: string): Promise<void> {
    await this.client.deleteIdentity(identityId);
    const i = this.created.indexOf(identityId);
    if (i >= 0) this.created.splice(i, 1);
  }

  /** Delete every inbox this kit created. Call it in `finally`. */
  async cleanup(): Promise<void> {
    for (const id of [...this.created]) await this.deleteInbox(id).catch(() => {});
  }
}
