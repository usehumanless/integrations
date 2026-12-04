import { describe, expect, it } from "vitest";
import { createHumanlessToolDefs, TOOL_NAMES, type HumanlessToolDef } from "../src/index.js";
import { fakeApi, IDENTITY, message } from "./fake-api.js";

const KEY = "hl_live_test";
function setup(routes: Parameters<typeof fakeApi>[0], extra: Record<string, unknown> = {}) {
  const api = fakeApi(routes);
  const defs = createHumanlessToolDefs({ apiKey: KEY, baseUrl: "https://api.test/v1", fetch: api.fetch, ...extra });
  const byName = Object.fromEntries(defs.map((d) => [d.name, d])) as Record<string, HumanlessToolDef>;
  const call = (name: string, input: unknown) => byName[name].run(byName[name].inputSchema.parse(input));
  return { ...api, defs, byName, call };
}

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

describe("tool definitions", () => {
  it("exposes the eleven MCP tools in order", () => {
    const { defs } = setup({});
    expect(defs.map((d) => d.name)).toEqual([...TOOL_NAMES]);
    for (const d of defs) expect(d.description.length).toBeGreaterThan(20);
  });

  it("filters with the tools option", () => {
    const { defs } = setup({}, { tools: ["create_verification_identity", "wait_for_verification_code"] });
    expect(defs.map((d) => d.name)).toEqual(["create_verification_identity", "wait_for_verification_code"]);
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
    const { byName } = setup({});
    expect(() => byName.create_verification_identity.inputSchema.parse({ channels: ["sms"] })).toThrow();
    expect(() => byName.wait_for_verification_code.inputSchema.parse({ identity_id: "x", channel: "sms" })).toThrow();
  });

  it("caps waits at 60 seconds like the MCP server", () => {
    const { byName } = setup({});
    expect(() => byName.wait_for_verification_code.inputSchema.parse({ identity_id: "idn_123", timeout_seconds: 61 })).toThrow();
  });
});

describe("create_verification_identity", () => {
  it("POSTs /v1/identities with the key and returns the identity", async () => {
    const { call, calls } = setup({ "POST /v1/identities": () => ({ status: 201, body: IDENTITY }) });
    const r = await call("create_verification_identity", { channels: ["email", "totp"], ttl_seconds: 600 });
    expect(calls[0]).toMatchObject({ method: "POST", path: "/v1/identities", body: { channels: ["email", "totp"], ttl_seconds: 600 }, auth: `Bearer ${KEY}` });
    expect(r).toMatchObject({ ok: true, identity_id: "idn_123", email: IDENTITY.email, totp_secret: IDENTITY.totp_secret });
    expect(typeof r.now_ms).toBe("number");
  });

  it("defaults to email and passes declared_platforms", async () => {
    const { call, calls } = setup({ "POST /v1/identities": () => ({ status: 201, body: IDENTITY }) });
    await call("create_verification_identity", {});
    await call("create_verification_identity", { declared_platforms: ["google"] });
    expect(calls[0].body).toEqual({ channels: ["email"] });
    expect(calls[1].body).toEqual({ channels: ["email"], declared_platforms: ["google"] });
  });

  it("hides the TOTP secret with exposeTotpSecrets: false", async () => {
    const { call } = setup({ "POST /v1/identities": () => ({ status: 201, body: IDENTITY }) }, { exposeTotpSecrets: false });
    expect(await call("create_verification_identity", {})).not.toHaveProperty("totp_secret");
  });

  it("returns API errors as results instead of throwing", async () => {
    const { call } = setup({
      "POST /v1/identities": () => ({
        status: 429,
        headers: { "retry-after": "30" },
        body: { error: { code: "plan_limit", message: "Too many active identities" } },
      }),
    });
    expect(await call("create_verification_identity", {})).toMatchObject({
      ok: false,
      error: { status: 429, code: "plan_limit", message: "Too many active identities", retry_after_seconds: 30 },
    });
  });
});

describe("wait_for_verification_code", () => {
  it("long-polls /wait and returns the OTP code", async () => {
    const { call, calls } = setup({ "GET /v1/identities/idn_123/wait": () => ({ body: message() }) });
    const r = await call("wait_for_verification_code", { identity_id: "idn_123", timeout_seconds: 30, since_unix_ms: 1764849600000 });
    expect(r).toMatchObject({ ok: true, status: "received", code: "482913", url: null, message: { sender: "demo@usehumanless.com" } });
    expect(calls[0].query).toMatchObject({ channel: "any", since: "1764849600000" });
    expect(Number(calls[0].query.timeout)).toBeLessThanOrEqual(30);
  });

  it("returns a magic link URL", async () => {
    const { call } = setup({
      "GET /v1/identities/idn_123/wait": () => ({ body: message({ type: "magic_link", code: null, url: "https://acme.test/verify?t=1" }) }),
    });
    expect(await call("wait_for_verification_code", { identity_id: "idn_123" })).toMatchObject({ ok: true, url: "https://acme.test/verify?t=1" });
  });

  it("reports a timeout as a normal result, like the MCP server", async () => {
    const { call } = setup({
      "GET /v1/identities/idn_123/wait": () => ({ status: 408, body: { error: { code: "timeout", message: "nothing yet" } } }),
    });
    const r = await call("wait_for_verification_code", { identity_id: "idn_123", timeout_seconds: 1 });
    expect(r).toMatchObject({ ok: true, status: "timeout", message: null });
  });
});

describe("get_totp_code / get_authenticator_code", () => {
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

  it("get_authenticator_code reads by authenticator_id", async () => {
    const { call, calls } = setup({
      "GET /v1/identities/idn_123/authenticators/auth_1/code": () => ({ body: { code: "999000", seconds_remaining: 12, issuer: "Acme" } }),
    });
    expect(await call("get_authenticator_code", { identity_id: "idn_123", authenticator_id: "auth_1" })).toMatchObject({ ok: true, code: "999000" });
    expect(calls).toHaveLength(1);
  });
});

describe("authenticators and backup codes", () => {
  it("enrolls from an otpauth URI without echoing the secret", async () => {
    const { call, calls } = setup({ "POST /v1/identities/idn_123/authenticators": () => ({ status: 201, body: enrolled }) });
    const uri = "otpauth://totp/Acme:sbx-abc?secret=JBSWY3DPEHPK3PXP&issuer=Acme";
    const r = await call("enroll_authenticator", { identity_id: "idn_123", otpauth_uri: uri });
    expect(calls[0].body).toEqual({ otpauth_uri: uri });
    expect(r).toMatchObject({ ok: true, authenticator_id: "auth_1", current_code: "777888" });
    expect(JSON.stringify(r)).not.toContain("JBSWY3DPEHPK3PXP");
  });

  it("sends a QR image as qr_image", async () => {
    const { call, calls } = setup({ "POST /v1/identities/idn_123/authenticators": () => ({ status: 201, body: enrolled }) });
    await call("enroll_authenticator", { identity_id: "idn_123", qr_image_base64: "data:image/png;base64,AAAA" });
    expect(calls[0].body).toEqual({ qr_image: "data:image/png;base64,AAAA" });
  });

  it("needs exactly one source", async () => {
    const { call, calls } = setup({});
    expect(await call("enroll_authenticator", { identity_id: "idn_123" })).toMatchObject({ ok: false, error: { message: /exactly one/ } });
    expect(await call("enroll_authenticator", { identity_id: "idn_123", secret: "AAAA", otpauth_uri: "otpauth://x" })).toMatchObject({ ok: false });
    expect(calls).toHaveLength(0);
  });

  it("lists, stores and uses backup codes, and revokes", async () => {
    const { call, calls } = setup({
      "GET /v1/identities/idn_123/authenticators": () => ({ body: { authenticators: [{ authenticator_id: "auth_1", issuer: "Acme" }] } }),
      "POST /v1/identities/idn_123/authenticators/auth_1/backup_codes": () => ({ body: { authenticator_id: "auth_1", stored: 2, remaining: 2 } }),
      "POST /v1/identities/idn_123/authenticators/auth_1/backup_codes/use": () => ({ body: { code: "aaaa-bbbb", remaining: 1 } }),
      "DELETE /v1/identities/idn_123/authenticators/auth_1": () => ({ body: { authenticator_id: "auth_1", status: "revoked" } }),
    });
    expect(await call("list_authenticators", { identity_id: "idn_123" })).toMatchObject({ ok: true, authenticators: [{ authenticator_id: "auth_1" }] });
    expect(await call("store_backup_codes", { identity_id: "idn_123", authenticator_id: "auth_1", codes: ["aaaa-bbbb", "cccc-dddd"] })).toMatchObject({ stored: 2 });
    expect(calls[1].body).toEqual({ codes: ["aaaa-bbbb", "cccc-dddd"] });
    expect(await call("use_backup_code", { identity_id: "idn_123", authenticator_id: "auth_1" })).toMatchObject({ code: "aaaa-bbbb", remaining: 1 });
    expect(await call("revoke_authenticator", { identity_id: "idn_123", authenticator_id: "auth_1" })).toMatchObject({ ok: true, status: "revoked" });
  });
});

describe("delete_verification_identity / list_identities", () => {
  it("DELETEs the identity", async () => {
    const { call, calls } = setup({ "DELETE /v1/identities/idn_123": () => ({ body: { identity_id: "idn_123", status: "deleted" } }) });
    expect(await call("delete_verification_identity", { identity_id: "idn_123" })).toMatchObject({ ok: true, status: "deleted" });
    expect(calls[0].method).toBe("DELETE");
  });

  it("lists identities with paging", async () => {
    const { call, calls } = setup({ "GET /v1/identities": () => ({ body: { identities: [IDENTITY], next_cursor: "c2" } }) });
    const r = await call("list_identities", { include_ended: true, limit: 1 });
    expect(calls[0].query).toEqual({ status: "all", limit: "1" });
    expect(r).toMatchObject({ ok: true, next_cursor: "c2", identities: [{ identity_id: "idn_123" }] });
  });
});
