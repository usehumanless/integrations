/**
 * Framework-agnostic core: one definition per Humanless tool (name, description, zod input schema, run()).
 * The adapters in ai-sdk.ts, mastra.ts and openai-agents.ts wrap these in each framework's own tool factory.
 *
 * Use only for apps and accounts you own or are authorized to use/test. Never for bulk or fake accounts,
 * or to get around someone else's verification.
 */
import { z } from "zod";
import { Humanless, HumanlessError, HumanlessTimeoutError } from "humanless";
import type { Identity, IdentityPage, Message, TotpCode } from "humanless";

export const TOOL_NAMES = [
  "create_identity",
  "wait_for_code",
  "wait_for_link",
  "get_totp_code",
  "enroll_authenticator",
  "delete_identity",
  "list_identities",
] as const;
export type HumanlessToolName = (typeof TOOL_NAMES)[number];

/** Result of an enrolled authenticator (mirrors the SDK's EnrolledAuthenticator). */
export interface EnrolledAuthenticator {
  authenticator_id: string;
  identity_id: string;
  identity_expires_at: string;
  warning: string;
  issuer: string | null;
  label: string | null;
  algorithm: string;
  digits: number;
  period: number;
  current_code: string;
  seconds_remaining: number;
}

export interface EnrollAuthenticatorInput {
  otpauthUri?: string;
  secret?: string;
  qrImage?: string;
  issuer?: string;
  label?: string;
}

/**
 * The subset of the `humanless` SDK client these tools call. A `Humanless` instance satisfies it.
 * `enrollAuthenticator`, `storeBackupCodes` and `getTotp`'s authenticator options exist in newer SDK releases;
 * when the client lacks them, the tools call the same REST endpoints directly (needs `apiKey`).
 */
export interface HumanlessClientLike {
  createIdentity(opts?: { channels?: ("email" | "sms" | "totp")[]; ttl_seconds?: number; domain?: string }): Promise<Identity>;
  deleteIdentity(identityId: string): Promise<{ identity_id: string; status: string }>;
  listIdentities(opts?: { status?: "active" | "all"; limit?: number; cursor?: string }): Promise<IdentityPage>;
  getTotp(identityId: string, opts?: { authenticatorId?: string; issuer?: string }): Promise<TotpCode>;
  waitForCode(opts: { identityId: string; timeout?: number; since?: number; signal?: AbortSignal }): Promise<Message & { code: string }>;
  waitForLink(opts: { identityId: string; timeout?: number; since?: number; signal?: AbortSignal }): Promise<Message & { url: string }>;
  enrollAuthenticator?(identityId: string, opts: EnrollAuthenticatorInput): Promise<EnrolledAuthenticator>;
  storeBackupCodes?(identityId: string, authenticatorId: string, codes: string[]): Promise<{ stored: number; remaining: number }>;
}

export interface HumanlessToolsOptions {
  /** Humanless API key. Default: process.env.HUMANLESS_API_KEY. Ignored when `client` is given (except for the REST fallback). */
  apiKey?: string;
  /** API origin. Default: process.env.HUMANLESS_BASE_URL or https://api.usehumanless.com. A trailing /v1 is accepted. */
  baseUrl?: string;
  /** Custom fetch (tests, proxies). */
  fetch?: typeof fetch;
  /** Bring your own SDK client (e.g. a shared `new Humanless(...)`). */
  client?: HumanlessClientLike;
  /** Only expose these tools (default: all seven). E.g. omit "delete_identity" for a read-mostly agent. */
  tools?: readonly HumanlessToolName[];
  /** Default wait for wait_for_code / wait_for_link, in seconds. Default 60. */
  defaultWaitSeconds?: number;
  /** Upper bound the model may ask for, in seconds. Default 300. */
  maxWaitSeconds?: number;
  /**
   * Include an identity's own TOTP secret in create_identity / list_identities output. Default false: secrets stay
   * out of the model's context, and the model reads codes with get_totp_code instead.
   */
  exposeTotpSecrets?: boolean;
}

/** A framework-agnostic tool definition. */
export interface HumanlessToolDef<S extends z.ZodObject = z.ZodObject> {
  name: HumanlessToolName;
  description: string;
  inputSchema: S;
  run(input: z.output<S>, signal?: AbortSignal): Promise<ToolResult>;
}

/** Every tool returns a JSON object. Failures are returned (not thrown) so the model can read and react to them. */
export type ToolResult = Record<string, unknown>;

const DEFAULT_BASE_URL = "https://api.usehumanless.com";

function env(name: string): string | undefined {
  const g = globalThis as { process?: { env?: Record<string, string | undefined> } };
  return g.process?.env?.[name];
}

function normalizeBaseUrl(u: string): string {
  return u.replace(/\/+$/, "").replace(/\/v1$/i, "").replace(/\/+$/, "");
}

/** Turns an error into a result object the model can act on. */
export function errorResult(e: unknown): ToolResult {
  if (e instanceof HumanlessTimeoutError) {
    return { ok: false, error: { code: "timeout", message: e.message, hint: "Nothing arrived in time. Check the app actually sent it, then call this tool again." } };
  }
  if (e instanceof HumanlessError) {
    const error: Record<string, unknown> = { status: e.status, code: e.code, message: e.message.replace(/^[a-z_0-9]+: /, "") };
    if (e.retryAfterSeconds !== undefined) error.retry_after_seconds = e.retryAfterSeconds;
    return { ok: false, error };
  }
  if (e instanceof Error && e.name === "AbortError") return { ok: false, error: { code: "aborted", message: "The call was aborted" } };
  return { ok: false, error: { code: "error", message: e instanceof Error ? e.message : String(e) } };
}

const identityId = z.string().min(1).describe("identity_id returned by create_identity");
const since = z
  .number()
  .int()
  .nonnegative()
  .optional()
  .describe(
    "Unix time in ms. Only messages received at/after it count. For a race-free wait, take now_ms from a previous Humanless tool result just BEFORE triggering the send.",
  );

export function createHumanlessToolDefs(opts: HumanlessToolsOptions = {}): HumanlessToolDef[] {
  const baseUrl = normalizeBaseUrl(opts.baseUrl ?? env("HUMANLESS_BASE_URL") ?? DEFAULT_BASE_URL);
  const apiKey = opts.apiKey ?? env("HUMANLESS_API_KEY");
  let client: HumanlessClientLike;
  if (opts.client) client = opts.client;
  else {
    if (!apiKey) throw new Error("@usehumanless/ai-tools: pass apiKey or client, or set HUMANLESS_API_KEY");
    client = new Humanless({ apiKey, baseUrl, fetch: opts.fetch }) as unknown as HumanlessClientLike;
  }
  const defaultWait = opts.defaultWaitSeconds ?? 60;
  const maxWait = opts.maxWaitSeconds ?? 300;

  /** Direct REST call, used only for endpoints the installed SDK release does not wrap yet. */
  async function rest<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
    if (!apiKey) {
      throw new Error("This Humanless SDK client has no authenticator support; upgrade the humanless package or pass apiKey");
    }
    const f = opts.fetch ?? globalThis.fetch.bind(globalThis);
    const res = await f(`${baseUrl}${path}`, {
      method,
      headers: {
        authorization: `Bearer ${apiKey}`,
        accept: "application/json",
        ...(body !== undefined ? { "content-type": "application/json" } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal,
    });
    const text = await res.text();
    let json: unknown = null;
    try {
      json = text ? JSON.parse(text) : null;
    } catch {
      /* non-JSON body */
    }
    if (!res.ok) {
      const err = (json as { error?: { code?: string; message?: string; details?: Record<string, unknown> } } | null)?.error;
      const ra = res.headers.get("retry-after");
      throw new HumanlessError(res.status, err?.code ?? `http_${res.status}`, err?.message ?? (text.slice(0, 200) || res.statusText), ra ? Number(ra) : undefined, err?.details);
    }
    return json as T;
  }
  const idPath = (id: string) => `/v1/identities/${encodeURIComponent(id)}`;

  const shapeIdentity = (i: Identity): ToolResult => {
    const out: ToolResult = {
      identity_id: i.identity_id,
      email: i.email,
      channels: i.channels.filter((c) => c !== "sms"),
      status: i.status,
      has_totp: i.channels.includes("totp"),
      expires_at: i.expires_at,
      created_at: i.created_at,
    };
    if (opts.exposeTotpSecrets && i.totp_secret) out.totp_secret = i.totp_secret;
    return out;
  };
  const shapeMessage = (m: Message): ToolResult => ({
    sender: m.sender,
    subject: m.subject,
    received_at: m.received_at,
    snippet: m.raw_snippet,
  });
  const clampWait = (s: number | undefined) => Math.min(Math.max(s ?? defaultWait, 1), maxWait);
  const safe =
    <I>(fn: (input: I, signal?: AbortSignal) => Promise<ToolResult>) =>
    async (input: I, signal?: AbortSignal): Promise<ToolResult> => {
      try {
        return { ok: true, ...(await fn(input, signal)), now_ms: Date.now() };
      } catch (e) {
        return { ...errorResult(e), now_ms: Date.now() };
      }
    };

  const createIdentitySchema = z.object({
    channels: z
      .array(z.enum(["email", "totp"]))
      .min(1)
      .optional()
      .describe('Default ["email"]. Add "totp" for a built-in authenticator secret on the identity.'),
    ttl_seconds: z.number().int().min(60).max(2_592_000).optional().describe("Lifetime in seconds (server default 1 hour)."),
  });
  const waitSchema = z.object({
    identity_id: identityId,
    timeout_seconds: z.number().int().min(1).max(maxWait).optional().describe(`How long to wait, in seconds (default ${defaultWait}, max ${maxWait}).`),
    since_ms: since,
  });
  const totpSchema = z.object({
    identity_id: identityId,
    authenticator_id: z.string().optional().describe("Pick an imported authenticator (from enroll_authenticator)."),
    issuer: z.string().optional().describe("Or pick an imported authenticator by issuer, e.g. \"Acme\"."),
  });
  const enrollSchema = z.object({
    identity_id: identityId,
    otpauth_uri: z.string().optional().describe("otpauth://totp/... URI from the site's 2FA setup page. Give exactly one of otpauth_uri, secret, qr_image."),
    secret: z.string().optional().describe('Base32 setup key (the "can\'t scan the code?" text).'),
    qr_image: z.string().optional().describe("The QR code as a PNG/JPEG data: URL or base64 string (max 2 MB)."),
    issuer: z.string().optional().describe("Site name, e.g. \"Acme\" (used to pick this authenticator later)."),
    label: z.string().optional(),
    backup_codes: z.array(z.string()).max(50).optional().describe("Recovery codes the site showed when 2FA was turned on, stored encrypted."),
  });
  const deleteSchema = z.object({ identity_id: identityId });
  const listSchema = z.object({
    status: z.enum(["active", "all"]).optional().describe('"active" (default) or "all" (also deleted/expired).'),
    limit: z.number().int().min(1).max(200).optional().describe("Page size (default 50)."),
    cursor: z.string().optional().describe("next_cursor from the previous page."),
  });

  const defs = [
    {
      name: "create_identity",
      description:
        "Create a disposable Humanless identity (email inbox, optionally a TOTP authenticator) for signing up to or logging in to an app you own or are authorized to test. Returns identity_id and email. Delete it with delete_identity when done.",
      inputSchema: createIdentitySchema,
      run: safe(async (i: z.output<typeof createIdentitySchema>) => shapeIdentity(await client.createIdentity({ channels: i.channels, ttl_seconds: i.ttl_seconds }))),
    },
    {
      name: "wait_for_code",
      description:
        "Wait for the next email to the identity that contains a one-time code (OTP / verification code) and return the parsed code. Call it right after triggering the send. Each message is returned once.",
      inputSchema: waitSchema,
      run: safe(async (i: z.output<typeof waitSchema>, signal?: AbortSignal) => {
        const m = await client.waitForCode({ identityId: i.identity_id, timeout: clampWait(i.timeout_seconds), since: i.since_ms, signal });
        return { code: m.code, ...shapeMessage(m) };
      }),
    },
    {
      name: "wait_for_link",
      description:
        "Wait for the next email to the identity that contains a magic link / verification link and return its URL. Call it right after triggering the send. Each message is returned once.",
      inputSchema: waitSchema,
      run: safe(async (i: z.output<typeof waitSchema>, signal?: AbortSignal) => {
        const m = await client.waitForLink({ identityId: i.identity_id, timeout: clampWait(i.timeout_seconds), since: i.since_ms, signal });
        return { url: m.url, ...shapeMessage(m) };
      }),
    },
    {
      name: "get_totp_code",
      description:
        "Get the current 2FA authenticator code for an identity: its built-in TOTP secret, or an imported authenticator (authenticator_id or issuer). If seconds_remaining is small, prefer next_code or call again.",
      inputSchema: totpSchema,
      run: safe(async (i: z.output<typeof totpSchema>, signal?: AbortSignal) => {
        const pick = i.authenticator_id || i.issuer;
        let t: TotpCode & { authenticator_id?: string; issuer?: string | null; next_code?: string };
        if (pick && typeof client.enrollAuthenticator !== "function") {
          const q = new URLSearchParams();
          if (i.authenticator_id) q.set("authenticator_id", i.authenticator_id);
          if (i.issuer) q.set("issuer", i.issuer);
          t = await rest("GET", `${idPath(i.identity_id)}/totp?${q}`, undefined, signal);
        } else {
          t = await client.getTotp(i.identity_id, pick ? { authenticatorId: i.authenticator_id, issuer: i.issuer } : undefined);
        }
        const out: ToolResult = { code: t.code, seconds_remaining: t.seconds_remaining };
        if (t.next_code) out.next_code = t.next_code;
        if (t.authenticator_id) out.authenticator_id = t.authenticator_id;
        if (t.issuer !== undefined) out.issuer = t.issuer;
        return out;
      }),
    },
    {
      name: "enroll_authenticator",
      description:
        "Import a site's authenticator-app 2FA into the identity (from its otpauth:// URI, base32 setup key, or QR image) for an account you own or are authorized to test. Returns authenticator_id and current_code to confirm setup on the site. The secret is stored encrypted and never returned.",
      inputSchema: enrollSchema,
      run: safe(async (i: z.output<typeof enrollSchema>, signal?: AbortSignal) => {
        const given = [i.otpauth_uri, i.secret, i.qr_image].filter((v) => v).length;
        if (given !== 1) throw new Error("Give exactly one of otpauth_uri, secret or qr_image");
        const sdkOpts: EnrollAuthenticatorInput = {
          otpauthUri: i.otpauth_uri || undefined,
          secret: i.secret || undefined,
          qrImage: i.qr_image || undefined,
          issuer: i.issuer || undefined,
          label: i.label || undefined,
        };
        const a: EnrolledAuthenticator =
          typeof client.enrollAuthenticator === "function"
            ? await client.enrollAuthenticator(i.identity_id, sdkOpts)
            : await rest(
                "POST",
                `${idPath(i.identity_id)}/authenticators`,
                { otpauth_uri: sdkOpts.otpauthUri, secret: sdkOpts.secret, qr_image: sdkOpts.qrImage, issuer: sdkOpts.issuer, label: sdkOpts.label },
                signal,
              );
        const out: ToolResult = {
          authenticator_id: a.authenticator_id,
          identity_id: a.identity_id,
          issuer: a.issuer,
          current_code: a.current_code,
          seconds_remaining: a.seconds_remaining,
          warning: a.warning,
        };
        if (i.backup_codes?.length) {
          const r =
            typeof client.storeBackupCodes === "function"
              ? await client.storeBackupCodes(i.identity_id, a.authenticator_id, i.backup_codes)
              : await rest<{ stored: number }>(
                  "POST",
                  `${idPath(i.identity_id)}/authenticators/${encodeURIComponent(a.authenticator_id)}/backup_codes`,
                  { codes: i.backup_codes },
                  signal,
                );
          out.backup_codes_stored = r.stored;
        }
        return out;
      }),
    },
    {
      name: "delete_identity",
      description: "Delete a Humanless identity you are finished with (its inbox and authenticators stop working). Idempotent.",
      inputSchema: deleteSchema,
      run: safe(async (i: z.output<typeof deleteSchema>) => {
        const r = await client.deleteIdentity(i.identity_id);
        return { identity_id: r.identity_id, status: r.status };
      }),
    },
    {
      name: "list_identities",
      description: "List the Humanless identities this API key can use, newest first. Pass next_cursor as cursor for the next page.",
      inputSchema: listSchema,
      run: safe(async (i: z.output<typeof listSchema>) => {
        const p = await client.listIdentities({ status: i.status, limit: i.limit, cursor: i.cursor });
        return { identities: p.identities.map(shapeIdentity), next_cursor: p.next_cursor };
      }),
    },
  ] as HumanlessToolDef[];

  const allow = opts.tools ? new Set(opts.tools) : null;
  return allow ? defs.filter((d) => allow.has(d.name)) : defs;
}
