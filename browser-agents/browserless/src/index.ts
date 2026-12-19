/**
 * Drop-in `getOtpFromInbox(email)` for Browserless's "Log In via Email OTP" example
 * (https://docs.browserless.io/examples/email-otp), backed by the Humanless REST API.
 * Zero dependencies: global fetch only (Node 18+). Works with Playwright, Puppeteer, BrowserQL or any other client.
 *
 * Use Humanless only for apps and accounts you own or are authorized to use or test.
 */

export const DEFAULT_BASE_URL = "https://api.usehumanless.com";
/** The server caps one long-poll at 60 s; longer timeouts are split into several polls. */
const MAX_POLL_S = 60;

export interface HumanlessOtpOptions {
  /** Defaults to HUMANLESS_API_KEY. */
  apiKey?: string;
  /** Defaults to HUMANLESS_BASE_URL, then https://api.usehumanless.com. */
  baseUrl?: string;
  /** Inbox lifetime for createInbox(), seconds (default 3600). */
  ttlSeconds?: number;
  fetch?: typeof fetch;
}

export interface GetOtpOptions {
  /** Total wait, ms (default 90 000). */
  timeoutMs?: number;
  /**
   * Only accept a code received at/after this epoch-ms time. Pass `Date.now()` taken just before the click that
   * sends the code for a race-free wait. Default: now minus `lookbackMs`, so a code that landed while the page was
   * still loading the OTP field is not missed.
   */
  since?: number;
  /** Default 120 000 (2 min). Ignored when `since` is given. */
  lookbackMs?: number;
  /** "email" (default), "sms" (a phone number you own, connected in Humanless) or "any". */
  channel?: "email" | "sms" | "any";
  /** Skip the email → identity lookup (also read from HUMANLESS_IDENTITY_ID). */
  identityId?: string;
}

export interface Inbox {
  identityId: string;
  email: string;
  expiresAt: string;
}

export class HumanlessOtpError extends Error {
  readonly status: number;
  readonly code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "HumanlessOtpError";
    this.status = status;
    this.code = code;
  }
}

function env(name: string): string | undefined {
  return typeof process !== "undefined" ? process.env?.[name] || undefined : undefined;
}

function normalize(u: string): string {
  return u.replace(/\/+$/, "").replace(/\/v1$/i, "");
}

async function parse(res: Response): Promise<any> {
  const text = await res.text();
  let json: any = null;
  try {
    json = text ? JSON.parse(text) : null;
  } catch {
    /* non-JSON body */
  }
  if (!res.ok) {
    throw new HumanlessOtpError(res.status, json?.error?.code ?? `http_${res.status}`, json?.error?.message ?? text.slice(0, 200));
  }
  return json;
}

export class HumanlessOtp {
  readonly baseUrl: string;
  /** email (lowercased) → identity id, filled by createInbox(), register() and lookups. */
  readonly #ids = new Map<string, string>();
  readonly #created: string[] = [];
  readonly #apiKey: string;
  readonly #fetch: typeof fetch;
  readonly #ttl: number;

  constructor(opts: HumanlessOtpOptions = {}) {
    const apiKey = opts.apiKey ?? env("HUMANLESS_API_KEY");
    if (!apiKey) throw new Error("humanless-browserless: pass apiKey or set HUMANLESS_API_KEY");
    this.#apiKey = apiKey;
    this.#fetch = opts.fetch ?? fetch;
    this.#ttl = opts.ttlSeconds ?? 3600;
    this.baseUrl = normalize(opts.baseUrl ?? env("HUMANLESS_BASE_URL") ?? DEFAULT_BASE_URL);
  }

  async #req(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<{ status: number; json: any }> {
    const res = await this.#fetch(`${this.baseUrl}/v1${path}`, {
      method,
      headers: {
        authorization: `Bearer ${this.#apiKey}`,
        accept: "application/json",
        ...(body !== undefined ? { "content-type": "application/json" } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal,
    });
    return { status: res.status, json: await parse(res) };
  }

  /** A fresh Humanless inbox to sign the test account up with. */
  async createInbox(): Promise<Inbox> {
    const { json } = await this.#req("POST", "/identities", { channels: ["email"], ttl_seconds: this.#ttl });
    this.#created.push(json.identity_id);
    this.register(json.email, json.identity_id);
    return { identityId: json.identity_id, email: json.email, expiresAt: json.expires_at };
  }

  /** Tell the helper which Humanless identity receives mail for `email` (e.g. a persistent identity id). */
  register(email: string, identityId: string): void {
    this.#ids.set(email.trim().toLowerCase(), identityId);
  }

  async #resolve(email: string, explicit?: string): Promise<string> {
    if (explicit) return explicit;
    const key = email.trim().toLowerCase();
    const known = this.#ids.get(key);
    if (known) return known;
    const fromEnv = env("HUMANLESS_IDENTITY_ID");
    if (fromEnv) return fromEnv;
    let cursor: string | null = null;
    try {
      do {
        const q: string = `/identities?limit=200${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`;
        const { json } = await this.#req("GET", q);
        for (const i of json.identities ?? []) if (i.email) this.#ids.set(String(i.email).toLowerCase(), i.identity_id);
        if (this.#ids.has(key)) return this.#ids.get(key)!;
        cursor = json.next_cursor ?? null;
      } while (cursor);
    } catch (e) {
      if (!(e instanceof HumanlessOtpError && e.status === 404)) throw e;
    }
    throw new Error(
      `humanless-browserless: no Humanless identity found for ${email}. Use createInbox(), register(email, identityId), ` +
        `pass { identityId } or set HUMANLESS_IDENTITY_ID.`,
    );
  }

  /**
   * Wait for the next one-time code sent to `email` and return it. Same signature as Browserless's stub:
   * `const otp = await getOtpFromInbox("user@example.com")`. Throws on timeout.
   */
  async getOtpFromInbox(email: string, opts: GetOtpOptions = {}): Promise<string> {
    const identityId = await this.#resolve(email, opts.identityId);
    const channel = opts.channel ?? "email";
    let since = opts.since ?? Date.now() - (opts.lookbackMs ?? 120_000);
    const deadline = Date.now() + (opts.timeoutMs ?? 90_000);
    for (;;) {
      const left = deadline - Date.now();
      if (left <= 0) break;
      const t = Math.max(1, Math.min(MAX_POLL_S, Math.ceil(left / 1000)));
      let r: { status: number; json: any };
      try {
        r = await this.#req("GET", `/identities/${encodeURIComponent(identityId)}/wait?channel=${channel}&timeout=${t}&since=${since}`);
      } catch (e) {
        if (e instanceof HumanlessOtpError && e.status === 408) continue; // nothing yet: poll again until the deadline
        throw e;
      }
      // 202: withheld for the account owner's approval; keep waiting for the decision.
      if (r.status === 202) continue;
      if (r.json?.code) return String(r.json.code);
      // A message without a code (newsletter, magic link): skip past it.
      const at = Date.parse(r.json?.received_at ?? "");
      if (Number.isFinite(at)) since = at + 1;
    }
    throw new HumanlessOtpError(408, "timeout", `humanless-browserless: no code for ${email} within ${opts.timeoutMs ?? 90_000} ms`);
  }

  /** Delete the inboxes createInbox() made. Call it in `finally`. */
  async cleanup(): Promise<void> {
    for (const id of this.#created.splice(0)) await this.#req("DELETE", `/identities/${encodeURIComponent(id)}`).catch(() => {});
  }
}

let shared: HumanlessOtp | undefined;

/**
 * Drop-in for Browserless's `getOtpFromInbox(email)` stub. Reads HUMANLESS_API_KEY (and HUMANLESS_IDENTITY_ID if
 * the email isn't found by lookup). Use `new HumanlessOtp()` instead to create inboxes or pass options per client.
 */
export async function getOtpFromInbox(email: string, opts: GetOtpOptions = {}): Promise<string> {
  shared ??= new HumanlessOtp();
  return shared.getOtpFromInbox(email, opts);
}
