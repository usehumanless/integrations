import { describe, expect, it } from "vitest";
import { createSandboxKey, HumanlessKit } from "../src/index.js";

function fakeApi() {
  const calls: { method: string; path: string; body: any; auth: string | null }[] = [];
  const f = (async (input: string | URL | Request, init?: RequestInit) => {
    const url = new URL(String(input));
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    const headers = new Headers(init?.headers);
    calls.push({ method, path: url.pathname, body, auth: headers.get("authorization") });
    const json = (status: number, b: unknown) => new Response(JSON.stringify(b), { status, headers: { "content-type": "application/json" } });
    if (method === "POST" && url.pathname === "/v1/sandbox/keys") return json(200, { key: "hl_live_sbx", expires_at: "t" });
    if (method === "POST" && url.pathname === "/v1/identities") return json(200, { identity_id: "id1", email: "a@x.test", expires_at: "t" });
    if (url.pathname === "/v1/identities/id1/wait")
      return json(200, { type: "otp", code: "123456", url: null, channel: "email", sender: "s", subject: null, received_at: "2026-01-01T00:00:00Z", raw_snippet: "" });
    if (method === "POST" && url.pathname === "/v1/identities/id1/authenticators")
      return json(200, { authenticator_id: "au1", current_code: "654321", seconds_remaining: 20, warning: "w" });
    if (url.pathname === "/v1/identities/id1/authenticators/au1/code") return json(200, { code: "111111", seconds_remaining: 12, next_code: undefined });
    if (method === "DELETE" && url.pathname === "/v1/identities/id1") return json(200, { identity_id: "id1", status: "deleted" });
    return json(404, { error: { code: "not_found", message: url.pathname } });
  }) as typeof fetch;
  return { f, calls };
}

describe("HumanlessKit", () => {
  it("runs the inbox -> code -> authenticator -> cleanup flow over the REST API", async () => {
    const { f, calls } = fakeApi();
    const kit = new HumanlessKit({ apiKey: "hl_live_test", baseUrl: "https://api.test/v1", fetch: f });
    const inbox = await kit.createInbox();
    expect(inbox).toEqual({ identityId: "id1", email: "a@x.test", expiresAt: "t" });
    expect(await kit.waitForEmailCode("id1", { since: 1700000000000 })).toBe("123456");
    const wait = calls.find((c) => c.path.endsWith("/wait"))!;
    expect(wait.auth).toBe("Bearer hl_live_test");
    const enrolled = await kit.enrollAuthenticator("id1", { otpauthUri: "otpauth://totp/A:b?secret=JBSWY3DPEHPK3PXP" });
    expect(enrolled).toMatchObject({ authenticatorId: "au1", code: "654321", secondsRemaining: 20 });
    expect(calls.at(-1)!.body).toEqual({ otpauth_uri: "otpauth://totp/A:b?secret=JBSWY3DPEHPK3PXP" });
    expect(await kit.freshAuthenticatorCode("id1", "au1")).toBe("111111");
    await kit.cleanup();
    expect(kit.created).toEqual([]);
    expect(calls.some((c) => c.method === "DELETE" && c.path === "/v1/identities/id1")).toBe(true);
  });

  it("mints a sandbox key without an API key", async () => {
    const { f, calls } = fakeApi();
    expect((await createSandboxKey({ baseUrl: "https://api.test", fetch: f })).key).toBe("hl_live_sbx");
    expect(calls[0].auth).toBeNull();
    expect(calls[0].body).toEqual({ utm_source: "humanless-stagehand", utm_medium: "package" });
  });

  it("tags a sandbox key with a caller's utm_source, medium and page", async () => {
    const { f, calls } = fakeApi();
    await createSandboxKey({ baseUrl: "https://api.test", fetch: f, utmSource: "gh-integrations", utmMedium: "example", page: "/stagehand/acme-signup" });
    expect(calls[0].body).toEqual({ utm_source: "gh-integrations", utm_medium: "example", page: "/stagehand/acme-signup" });
  });

  it("surfaces API errors with their code", async () => {
    const { f } = fakeApi();
    const kit = new HumanlessKit({ apiKey: "hl_live_test", baseUrl: "https://api.test", fetch: f });
    await expect(kit.getAuthenticatorCode("nope", "x")).rejects.toMatchObject({ code: "not_found", status: 404 });
  });
});
