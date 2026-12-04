import { describe, expect, it } from "vitest";
import { createHumanlessToolDefs, TOOL_NAMES, type HumanlessToolDef } from "../src/index.js";
import { fakeApi, IDENTITY, message } from "./fake-api.js";

const KEY = "hl_live_test";
function setup(routes: Parameters<typeof fakeApi>[0], extra: Record<string, unknown> = {}) {
  const api = fakeApi(routes);
  const defs = createHumanlessToolDefs({ apiKey: KEY, baseUrl: "https://api.test/v1", fetch: api.fetch, ...extra });
  const byName = Object.fromEntries(defs.map((d) => [d.name, d])) as Record<string, HumanlessToolDef>;
  const call = (name: string, input: unknown) => byName[name].run(byName[name].inputSchema.parse(input));
  return { ...api, defs, call };
}

describe("tool definitions", () => {
  it("exposes the seven tools in order", () => {
    const { defs } = setup({});
    expect(defs.map((d) => d.name)).toEqual([...TOOL_NAMES]);
    for (const d of defs) expect(d.description.length).toBeGreaterThan(20);
  });

  it("filters with the tools option", () => {
    const { defs } = setup({}, { tools: ["create_identity", "wait_for_code"] });
    expect(defs.map((d) => d.name)).toEqual(["create_identity", "wait_for_code"]);
  });

  it("needs an API key or client", () => {
    const prev = process.env.HUMANLESS_API_KEY;
    delete process.env.HUMANLESS_API_KEY;
    try {
      expect(() => createHumanlessToolDefs({})).toThrow(/apiKey/);
    } finally {
      if (prev !== undefined) process.env.HUMANLESS_API_KEY = prev;
    }
  });

  it("never offers SMS", () => {
    const { defs } = setup({});
    const create = defs.find((d) => d.name === "create_identity")!;
    expect(() => create.inputSchema.parse({ channels: ["sms"] })).toThrow();
  });
});

describe("create_identity", () => {
  it("POSTs /v1/identities with the key and hides the TOTP secret by default", async () => {
    const { call, calls } = setup({ "POST /v1/identities": () => ({ status: 201, body: IDENTITY }) });
    const r = await call("create_identity", { channels: ["email", "totp"], ttl_seconds: 600 });
    expect(calls[0]).toMatchObject({ method: "POST", path: "/v1/identities", body: { channels: ["email", "totp"], ttl_seconds: 600 }, auth: `Bearer ${KEY}` });
    expect(r).toMatchObject({ ok: true, identity_id: "idn_123", email: IDENTITY.email, has_totp: true });
    expect(r).not.toHaveProperty("totp_secret");
    expect(typeof r.now_ms).toBe("number");
  });

  it("includes the TOTP secret with exposeTotpSecrets", async () => {
    const { call } = setup({ "POST /v1/identities": () => ({ status: 201, body: IDENTITY }) }, { exposeTotpSecrets: true });
    expect(await call("create_identity", {})).toMatchObject({ totp_secret: IDENTITY.totp_secret });
  });

  it("returns API errors as results instead of throwing", async () => {
    const { call } = setup({
      "POST /v1/identities": () => ({
        status: 429,
        headers: { "retry-after": "30" },
        body: { error: { code: "plan_limit", message: "Too many active identities" } },
      }),
    });
    expect(await call("create_identity", {})).toMatchObject({
      ok: false,
      error: { status: 429, code: "plan_limit", message: "Too many active identities", retry_after_seconds: 30 },
    });
  });
});

describe("wait_for_code / wait_for_link", () => {
  it("long-polls /wait and skips messages without a code", async () => {
    const { call, calls } = setup({
      "GET /v1/identities/idn_123/wait": [
        () => ({ body: message({ type: "magic_link", code: null, url: "https://acme.test/x" }) }),
        () => ({ body: message() }),
      ],
    });
    const r = await call("wait_for_code", { identity_id: "idn_123", timeout_seconds: 30, since_ms: 1764849600000 });
    expect(r).toMatchObject({ ok: true, code: "482913", sender: "demo@usehumanless.com", subject: "Your Acme verification code" });
    expect(calls).toHaveLength(2);
    expect(calls[0].query).toMatchObject({ channel: "any", since: "1764849600000" });
    expect(Number(calls[0].query.timeout)).toBeLessThanOrEqual(30);
  });

  it("returns the magic link URL", async () => {
    const { call } = setup({
      "GET /v1/identities/idn_123/wait": () => ({ body: message({ type: "magic_link", code: null, url: "https://acme.test/verify?t=1" }) }),
    });
    expect(await call("wait_for_link", { identity_id: "idn_123" })).toMatchObject({ ok: true, url: "https://acme.test/verify?t=1" });
  });

  it("rejects waits above maxWaitSeconds", () => {
    const { defs } = setup({}, { maxWaitSeconds: 120 });
    expect(() => defs[1].inputSchema.parse({ identity_id: "idn_123", timeout_seconds: 121 })).toThrow();
  });

  it("reports a timeout as a result", async () => {
    const { call } = setup({
      "GET /v1/identities/idn_123/wait": () => ({ status: 408, body: { error: { code: "timeout", message: "nothing yet" } } }),
    });
    const r = await call("wait_for_code", { identity_id: "idn_123", timeout_seconds: 1 });
    expect(r).toMatchObject({ ok: false, error: { code: "timeout" } });
  });
});

describe("get_totp_code", () => {
  it("reads the identity's own TOTP code", async () => {
    const { call, calls } = setup({ "GET /v1/identities/idn_123/totp": () => ({ body: { code: "123456", seconds_remaining: 21 } }) });
    expect(await call("get_totp_code", { identity_id: "idn_123" })).toMatchObject({ ok: true, code: "123456", seconds_remaining: 21 });
    expect(calls[0].query).toEqual({});
  });

  it("picks an imported authenticator by issuer", async () => {
    const { call, calls } = setup({
      "GET /v1/identities/idn_123/totp": () => ({
        body: { code: "654321", seconds_remaining: 4, next_code: "111222", authenticator_id: "auth_1", issuer: "Acme" },
      }),
    });
    const r = await call("get_totp_code", { identity_id: "idn_123", issuer: "Acme" });
    expect(calls[0].query).toEqual({ issuer: "Acme" });
    expect(r).toMatchObject({ code: "654321", next_code: "111222", authenticator_id: "auth_1", issuer: "Acme" });
  });
});

describe("enroll_authenticator", () => {
  const enrolled = {
    authenticator_id: "auth_1",
    identity_id: "idn_123",
    identity_expires_at: IDENTITY.expires_at,
    warning: "This authenticator ends with its identity",
    issuer: "Acme",
    label: "sbx-abc",
    algorithm: "SHA1",
    digits: 6,
    period: 30,
    current_code: "777888",
    seconds_remaining: 17,
  };

  it("enrolls from an otpauth URI and stores backup codes", async () => {
    const { call, calls } = setup({
      "POST /v1/identities/idn_123/authenticators": () => ({ status: 201, body: enrolled }),
      "POST /v1/identities/idn_123/authenticators/auth_1/backup_codes": () => ({ body: { authenticator_id: "auth_1", stored: 2, remaining: 2 } }),
    });
    const uri = "otpauth://totp/Acme:sbx-abc?secret=JBSWY3DPEHPK3PXP&issuer=Acme";
    const r = await call("enroll_authenticator", { identity_id: "idn_123", otpauth_uri: uri, backup_codes: ["aaaa-bbbb", "cccc-dddd"] });
    expect(calls[0].body).toEqual({ otpauth_uri: uri });
    expect(calls[1].body).toEqual({ codes: ["aaaa-bbbb", "cccc-dddd"] });
    expect(r).toMatchObject({ ok: true, authenticator_id: "auth_1", current_code: "777888", backup_codes_stored: 2 });
    expect(JSON.stringify(r)).not.toContain("JBSWY3DPEHPK3PXP");
  });

  it("needs exactly one source", async () => {
    const { call, calls } = setup({});
    expect(await call("enroll_authenticator", { identity_id: "idn_123" })).toMatchObject({ ok: false, error: { message: /exactly one/ } });
    expect(await call("enroll_authenticator", { identity_id: "idn_123", secret: "AAAA", otpauth_uri: "otpauth://x" })).toMatchObject({ ok: false });
    expect(calls).toHaveLength(0);
  });

  it("uses the SDK client's enrollAuthenticator when it has one", async () => {
    const seen: unknown[] = [];
    const client = {
      enrollAuthenticator: async (id: string, o: unknown) => (seen.push([id, o]), enrolled),
    } as never;
    const [enroll] = createHumanlessToolDefs({ client, tools: ["enroll_authenticator"] });
    const r = await enroll.run(enroll.inputSchema.parse({ identity_id: "idn_123", secret: "JBSWY3DPEHPK3PXP", issuer: "Acme" }));
    expect(seen).toEqual([["idn_123", { secret: "JBSWY3DPEHPK3PXP", issuer: "Acme" }]]);
    expect(r).toMatchObject({ ok: true, authenticator_id: "auth_1" });
  });
});

describe("delete_identity / list_identities", () => {
  it("DELETEs the identity", async () => {
    const { call, calls } = setup({ "DELETE /v1/identities/idn_123": () => ({ body: { identity_id: "idn_123", status: "deleted" } }) });
    expect(await call("delete_identity", { identity_id: "idn_123" })).toMatchObject({ ok: true, status: "deleted" });
    expect(calls[0].method).toBe("DELETE");
  });

  it("lists identities with paging", async () => {
    const { call, calls } = setup({ "GET /v1/identities": () => ({ body: { identities: [IDENTITY], next_cursor: "c2" } }) });
    const r = await call("list_identities", { status: "all", limit: 1 });
    expect(calls[0].query).toEqual({ status: "all", limit: "1" });
    expect(r).toMatchObject({ ok: true, next_cursor: "c2", identities: [{ identity_id: "idn_123" }] });
    expect(JSON.stringify(r)).not.toContain(IDENTITY.totp_secret);
  });
});
