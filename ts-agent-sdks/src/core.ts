/**
 * Framework-agnostic core: one definition per Humanless tool (name, description, zod input schema, run()).
 * The adapters in ai-sdk.ts, mastra.ts and openai-agents.ts wrap these in each framework's own tool factory.
 *
 * Tool names, descriptions and parameter descriptions are the ones the Humanless remote MCP server uses
 * (see mcp-tools.ts), so an agent sees the same tools over MCP and here. SMS is not exposed (coming soon).
 *
 * Use only for apps and accounts you own or are authorized to test. Never for bulk or fake accounts,
 * or to get around someone else's verification.
 */
import { z } from "zod";
import { Humanless, HumanlessError, HumanlessTimeoutError } from "humanless";
import type { Identity, IdentityPage, Message, TotpCode } from "humanless";
import { MCP_TOOLS } from "./mcp-tools.js";

export const TOOL_NAMES = [
  "create_verification_identity",
  "wait_for_verification_code",
  "get_totp_code",
  "enroll_authenticator",
  "list_authenticators",
  "get_authenticator_code",
  "store_backup_codes",
  "use_backup_code",
  "revoke_authenticator",
  "delete_verification_identity",
  "list_identities",
] as const;
export type HumanlessToolName = (typeof TOOL_NAMES)[number];

/** Same limits as the MCP server's wait_for_verification_code. */
export const WAIT_DEFAULT_TIMEOUT_S = 30;
export const WAIT_MAX_TIMEOUT_S = 60;

/**
 * The subset of the `humanless` SDK client these tools call. A `Humanless` instance satisfies it.
 * Authenticator and backup-code tools call the REST API directly (the SDK does not wrap them yet), so they need `apiKey`.
 */
export interface HumanlessClientLike {
  createIdentity(opts?: Record<string, unknown>): Promise<Identity>;
  deleteIdentity(identityId: string): Promise<{ identity_id: string; status: string }>;
  listIdentities(opts?: { status?: "active" | "all"; limit?: number; cursor?: string }): Promise<IdentityPage>;
  getTotp(identityId: string): Promise<TotpCode>;
  waitForMessage(opts: { identityId: string; channel?: "any" | "email" | "sms"; timeout?: number; since?: number; signal?: AbortSignal }): Promise<Message>;
}

export interface HumanlessToolsOptions {
  /** Humanless API key. Default: process.env.HUMANLESS_API_KEY. Prefer a scoped per-agent key. */
  apiKey?: string;
  /** API origin. Default: process.env.HUMANLESS_BASE_URL or https://api.usehumanless.com. A trailing /v1 is accepted. */
  baseUrl?: string;
  /** Custom fetch (tests, proxies). */
  fetch?: typeof fetch;
  /** Bring your own SDK client (e.g. a shared `new Humanless(...)`). Authenticator tools still need `apiKey`. */
  client?: HumanlessClientLike;
  /** Only expose these tools (default: all eleven). E.g. leave out "delete_verification_identity" for a read-mostly agent. */
  tools?: readonly HumanlessToolName[];
  /**
   * Include an identity's own TOTP secret in create_verification_identity / list_identities results, as the MCP
   * server does. Default true. Set false to keep secrets out of the model's context (it reads codes with get_totp_code).
   */
  exposeTotpSecrets?: boolean;
}

/** A framework-agnostic tool definition. */
export interface HumanlessToolDef<S extends z.ZodObject = z.ZodObject> {
  name: HumanlessToolName;
  title: string;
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

/** Turns an error into a result object the model can act on (same fields as the MCP server's error results). */
export function errorResult(e: unknown): ToolResult {
  if (e instanceof HumanlessError) {
    const error: Record<string, unknown> = {
      status: e.status,
      code: e.code,
      message: e.message.replace(/^[a-z_0-9]+: /, ""),
      retry_after_seconds: e.retryAfterSeconds ?? null,
    };
    if (e.details) error.details = e.details;
    return { ok: false, error };
  }
  if (e instanceof Error && e.name === "AbortError") return { ok: false, error: { code: "aborted", message: "The call was aborted" } };
  return { ok: false, error: { code: "error", message: e instanceof Error ? e.message : String(e) } };
}

const P = MCP_TOOLS;
const authId = z.string().max(64);

export function createHumanlessToolDefs(opts: HumanlessToolsOptions = {}): HumanlessToolDef[] {
  const baseUrl = normalizeBaseUrl(opts.baseUrl ?? env("HUMANLESS_BASE_URL") ?? DEFAULT_BASE_URL);
  const apiKey = opts.apiKey ?? env("HUMANLESS_API_KEY");
  let client: HumanlessClientLike;
  if (opts.client) client = opts.client;
  else {
    if (!apiKey) throw new Error("@usehumanless/ai-tools: pass apiKey or client, or set HUMANLESS_API_KEY");
    client = new Humanless({ apiKey, baseUrl, fetch: opts.fetch }) as unknown as HumanlessClientLike;
  }
  const exposeSecrets = opts.exposeTotpSecrets ?? true;

  /** Direct REST call, for endpoints the `humanless` SDK does not wrap yet. */
  async function rest<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
    if (!apiKey) throw new Error("This tool calls the Humanless REST API directly: pass apiKey (or set HUMANLESS_API_KEY)");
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
  const authPath = (id: string, a: string) => `${idPath(id)}/authenticators/${encodeURIComponent(a)}`;

  const shapeIdentity = (i: Identity): ToolResult => {
    const out: ToolResult = { ...i };
    if (!exposeSecrets) delete out.totp_secret;
    return out;
  };
  const safe =
    <I>(fn: (input: I, signal?: AbortSignal) => Promise<ToolResult>) =>
    async (input: I, signal?: AbortSignal): Promise<ToolResult> => {
      try {
        return { ok: true, ...(await fn(input, signal)), now_ms: Date.now() };
      } catch (e) {
        return { ...errorResult(e), now_ms: Date.now() };
      }
    };

  // ---- input schemas: same fields and descriptions as the MCP server (SMS left out) ----
  const create = P.create_verification_identity.params;
  const createSchema = z.object({
    channels: z.array(z.enum(["email", "totp"])).min(1).max(2).optional().describe(create.channels),
    ttl_seconds: z.number().int().positive().optional().describe(create.ttl_seconds),
    domain: z.string().min(1).max(253).optional().describe(create.domain),
    declared_platforms: z.array(z.string().min(1).max(40)).max(5).optional().describe(create.declared_platforms),
  });
  const wait = P.wait_for_verification_code.params;
  const waitSchema = z.object({
    identity_id: z.string().min(1).describe(wait.identity_id),
    channel: z.enum(["any", "email"]).optional().describe(wait.channel),
    timeout_seconds: z.number().min(0).max(WAIT_MAX_TIMEOUT_S).optional().describe(wait.timeout_seconds),
    since_unix_ms: z.number().int().nonnegative().optional().describe(wait.since_unix_ms),
  });
  const totp = P.get_totp_code.params;
  const totpSchema = z.object({
    identity_id: z.string().min(1).describe(totp.identity_id),
    authenticator_id: authId.optional().describe(totp.authenticator_id),
    issuer: z.string().min(1).max(200).optional().describe(totp.issuer),
  });
  const enroll = P.enroll_authenticator.params;
  const enrollSchema = z.object({
    identity_id: z.string().min(1).describe(enroll.identity_id),
    otpauth_uri: z.string().max(4096).optional().describe(enroll.otpauth_uri),
    secret: z.string().max(512).optional().describe(enroll.secret),
    qr_image_base64: z.string().max(Math.ceil((2 * 1024 * 1024 * 4) / 3) + 200).optional().describe(enroll.qr_image_base64),
    issuer: z.string().max(200).optional().describe(enroll.issuer),
    label: z.string().max(200).optional().describe(enroll.label),
    algorithm: z.string().max(10).optional().describe(enroll.algorithm),
    digits: z.union([z.literal(6), z.literal(8)]).optional().describe(enroll.digits),
    period: z.number().int().min(10).max(300).optional().describe(enroll.period),
  });
  const listAuthSchema = z.object({ identity_id: z.string().min(1).describe(P.list_authenticators.params.identity_id) });
  const code = P.get_authenticator_code.params;
  const authCodeSchema = z.object({
    identity_id: z.string().min(1).describe(code.identity_id),
    authenticator_id: authId.optional().describe(code.authenticator_id),
    issuer: z.string().min(1).max(200).optional().describe(code.issuer),
  });
  const store = P.store_backup_codes.params;
  const storeSchema = z.object({
    identity_id: z.string().min(1).describe(store.identity_id),
    authenticator_id: authId.describe(store.authenticator_id),
    codes: z.array(z.string().max(64)).min(1).max(50).describe(store.codes),
  });
  const useSchema = z.object({
    identity_id: z.string().min(1).describe(P.use_backup_code.params.identity_id),
    authenticator_id: authId.describe(P.use_backup_code.params.authenticator_id),
  });
  const revokeSchema = z.object({
    identity_id: z.string().min(1).describe(P.revoke_authenticator.params.identity_id),
    authenticator_id: authId.describe(P.revoke_authenticator.params.authenticator_id),
  });
  const deleteSchema = z.object({ identity_id: z.string().min(1).describe(P.delete_verification_identity.params.identity_id) });
  const list = P.list_identities.params;
  const listSchema = z.object({
    include_ended: z.boolean().optional().describe(list.include_ended),
    limit: z.number().int().min(1).max(200).optional().describe(list.limit),
    cursor: z.string().optional().describe(list.cursor),
  });

  type TotpResult = TotpCode & { authenticator_id?: string; issuer?: string | null; next_code?: string };
  const def = <S extends z.ZodObject>(
    name: HumanlessToolName,
    inputSchema: S,
    run: (i: z.output<S>, signal?: AbortSignal) => Promise<ToolResult>,
  ): HumanlessToolDef => ({ name, title: P[name].title, description: P[name].description, inputSchema, run: safe(run) }) as unknown as HumanlessToolDef;

  const defs: HumanlessToolDef[] = [
    def("create_verification_identity", createSchema, async (i) => {
      const body: Record<string, unknown> = { channels: i.channels ?? ["email"] };
      if (i.ttl_seconds !== undefined) body.ttl_seconds = i.ttl_seconds;
      if (i.domain) body.domain = i.domain;
      if (i.declared_platforms?.length) body.declared_platforms = i.declared_platforms;
      return shapeIdentity(await client.createIdentity(body));
    }),
    def("wait_for_verification_code", waitSchema, async (i, signal) => {
      const timeout = i.timeout_seconds ?? WAIT_DEFAULT_TIMEOUT_S;
      try {
        const m = await client.waitForMessage({ identityId: i.identity_id, channel: i.channel ?? "any", timeout: Math.max(timeout, 1), since: i.since_unix_ms, signal });
        return { status: "received", identity_id: i.identity_id, code: m.code, url: m.url, message: m };
      } catch (e) {
        if (!(e instanceof HumanlessTimeoutError)) throw e;
        return {
          status: "timeout",
          identity_id: i.identity_id,
          message: null,
          hint: `No message arrived within ${timeout} seconds. Nothing is wrong yet: make sure the form was submitted, then call wait_for_verification_code again with the same identity_id.`,
        };
      }
    }),
    def("get_totp_code", totpSchema, async (i, signal) => {
      if (!i.authenticator_id && !i.issuer) return { ...(await client.getTotp(i.identity_id)) };
      const q = new URLSearchParams();
      if (i.authenticator_id) q.set("authenticator_id", i.authenticator_id);
      if (i.issuer) q.set("issuer", i.issuer);
      return { ...(await rest<TotpResult>("GET", `${idPath(i.identity_id)}/totp?${q}`, undefined, signal)) };
    }),
    def("enroll_authenticator", enrollSchema, async (i, signal) => {
      const given = [i.otpauth_uri, i.secret, i.qr_image_base64].filter((v) => v).length;
      if (given !== 1) throw new Error("Pass exactly one of otpauth_uri, secret or qr_image_base64");
      const body = {
        otpauth_uri: i.otpauth_uri || undefined,
        secret: i.secret || undefined,
        qr_image: i.qr_image_base64 || undefined,
        issuer: i.issuer || undefined,
        label: i.label || undefined,
        algorithm: i.algorithm || undefined,
        digits: i.digits,
        period: i.period,
      };
      return await rest<ToolResult>("POST", `${idPath(i.identity_id)}/authenticators`, body, signal);
    }),
    def("list_authenticators", listAuthSchema, async (i, signal) => await rest<ToolResult>("GET", `${idPath(i.identity_id)}/authenticators`, undefined, signal)),
    def("get_authenticator_code", authCodeSchema, async (i, signal) => {
      if (i.authenticator_id) return await rest<ToolResult>("GET", `${authPath(i.identity_id, i.authenticator_id)}/code`, undefined, signal);
      if (!i.issuer) throw new Error("Pass authenticator_id or issuer");
      return await rest<ToolResult>("GET", `${idPath(i.identity_id)}/totp?${new URLSearchParams({ issuer: i.issuer })}`, undefined, signal);
    }),
    def("store_backup_codes", storeSchema, async (i, signal) =>
      await rest<ToolResult>("POST", `${authPath(i.identity_id, i.authenticator_id)}/backup_codes`, { codes: i.codes }, signal),
    ),
    def("use_backup_code", useSchema, async (i, signal) =>
      await rest<ToolResult>("POST", `${authPath(i.identity_id, i.authenticator_id)}/backup_codes/use`, undefined, signal),
    ),
    def("revoke_authenticator", revokeSchema, async (i, signal) => await rest<ToolResult>("DELETE", authPath(i.identity_id, i.authenticator_id), undefined, signal)),
    def("delete_verification_identity", deleteSchema, async (i) => ({ ...(await client.deleteIdentity(i.identity_id)) })),
    def("list_identities", listSchema, async (i) => {
      const p = await client.listIdentities({ status: i.include_ended ? "all" : "active", limit: i.limit ?? 50, cursor: i.cursor });
      return { identities: p.identities.map(shapeIdentity), next_cursor: p.next_cursor };
    }),
  ];

  const allow = opts.tools ? new Set(opts.tools) : null;
  return allow ? defs.filter((d) => allow.has(d.name)) : defs;
}
