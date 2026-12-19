import { test } from "node:test";
import assert from "node:assert/strict";
import { HumanlessOtp, HumanlessOtpError, getOtpFromInbox } from "../src/index.ts";

type Reply = { status: number; body?: unknown };
function fakeFetch(replies: Reply[]) {
  const calls: { method: string; url: string; auth: string | null; body?: string }[] = [];
  const f = (async (url: string, init: RequestInit = {}) => {
    calls.push({ method: init.method ?? "GET", url, auth: new Headers(init.headers).get("authorization"), body: init.body as string });
    const r = replies.shift();
    if (!r) throw new Error(`unexpected call ${url}`);
    return new Response(r.body === undefined ? "" : JSON.stringify(r.body), { status: r.status });
  }) as unknown as typeof fetch;
  return { f, calls };
}
const msg = (code: string | null, at = "2026-12-19T06:00:00.000Z") => ({ type: code ? "otp" : "raw", code, url: null, channel: "email", received_at: at });

test("createInbox then getOtpFromInbox(email) waits on that identity and returns the code", async () => {
  const { f, calls } = fakeFetch([
    { status: 201, body: { identity_id: "id_1", email: "x@in.usehumanless.com", expires_at: "z" } },
    { status: 200, body: msg("482913") },
  ]);
  const h = new HumanlessOtp({ apiKey: "hl_k", baseUrl: "https://api.test/v1/", fetch: f });
  const inbox = await h.createInbox();
  const before = Date.now();
  const otp = await h.getOtpFromInbox("X@in.usehumanless.com");
  assert.equal(otp, "482913");
  assert.equal(inbox.email, "x@in.usehumanless.com");
  assert.equal(calls[0]!.url, "https://api.test/v1/identities");
  assert.equal(calls[0]!.auth, "Bearer hl_k");
  assert.deepEqual(JSON.parse(calls[0]!.body!), { channels: ["email"], ttl_seconds: 3600 });
  const u = new URL(calls[1]!.url);
  assert.equal(u.pathname, "/v1/identities/id_1/wait");
  assert.equal(u.searchParams.get("channel"), "email");
  assert.equal(u.searchParams.get("timeout"), "60");
  const since = Number(u.searchParams.get("since"));
  assert.ok(since <= before - 119_000 && since >= before - 121_000, "default 2 min lookback");
});

test("unknown email is resolved by listing identities, across pages", async () => {
  const { f, calls } = fakeFetch([
    { status: 200, body: { identities: [{ identity_id: "a", email: "a@x" }], next_cursor: "a" } },
    { status: 200, body: { identities: [{ identity_id: "b", email: "user@x" }], next_cursor: null } },
    { status: 200, body: msg("111111") },
  ]);
  const h = new HumanlessOtp({ apiKey: "k", baseUrl: "https://api.test", fetch: f });
  assert.equal(await h.getOtpFromInbox("user@x", { since: 5 }), "111111");
  assert.match(calls[1]!.url, /cursor=a/);
  assert.match(calls[2]!.url, /\/identities\/b\/wait\?.*since=5/);
});

test("listing unavailable (404) gives an actionable error", async () => {
  const { f } = fakeFetch([{ status: 404, body: { error: { code: "route_not_found", message: "No such API route" } } }]);
  const h = new HumanlessOtp({ apiKey: "k", baseUrl: "https://api.test", fetch: f });
  await assert.rejects(h.getOtpFromInbox("user@x"), /register\(email, identityId\)/);
});

test("408 timeouts, 202 approval-pending and code-less messages keep waiting", async () => {
  const { f, calls } = fakeFetch([
    { status: 408, body: { error: { code: "timeout", message: "no message" } } },
    { status: 202, body: { ...msg(null), status: "approval_pending" } },
    { status: 200, body: msg(null, "2026-12-19T06:00:01.000Z") },
    { status: 200, body: { ...msg("777000"), channel: "sms" } },
  ]);
  const h = new HumanlessOtp({ apiKey: "k", baseUrl: "https://api.test", fetch: f });
  assert.equal(await h.getOtpFromInbox("p@x", { identityId: "id_9", channel: "sms", since: 1 }), "777000");
  assert.equal(calls.length, 4);
  assert.match(calls[0]!.url, /channel=sms/);
  assert.match(calls[3]!.url, new RegExp(`since=${Date.parse("2026-12-19T06:00:01.000Z") + 1}`));
});

test("throws a timeout error after timeoutMs, and other API errors immediately", async () => {
  // Every poll answers 408, so the number of polls before the deadline (timing-dependent) can't fail the test.
  let polls = 0;
  const always408 = (async () => { polls++; return new Response("{}", { status: 408 }); }) as unknown as typeof fetch;
  const h1 = new HumanlessOtp({ apiKey: "k", fetch: always408 });
  await assert.rejects(h1.getOtpFromInbox("p@x", { identityId: "i", timeoutMs: 20 }), (e: unknown) => e instanceof HumanlessOtpError && e.status === 408 && /within 20 ms/.test(e.message));
  assert.ok(polls >= 1, "polled at least once before timing out");
  const h2 = new HumanlessOtp({ apiKey: "k", fetch: fakeFetch([{ status: 401, body: { error: { code: "unauthorized", message: "bad key" } } }]).f });
  await assert.rejects(h2.getOtpFromInbox("p@x", { identityId: "i" }), (e: unknown) => e instanceof HumanlessOtpError && e.code === "unauthorized");
});

test("cleanup deletes created inboxes; missing key throws", async () => {
  const { f, calls } = fakeFetch([
    { status: 201, body: { identity_id: "id_1", email: "e@x", expires_at: "z" } },
    { status: 200, body: { deleted: true } },
  ]);
  const h = new HumanlessOtp({ apiKey: "k", baseUrl: "https://api.test", fetch: f });
  await h.createInbox();
  await h.cleanup();
  assert.equal(calls[1]!.method, "DELETE");
  assert.match(calls[1]!.url, /\/v1\/identities\/id_1$/);
  const saved = process.env.HUMANLESS_API_KEY;
  delete process.env.HUMANLESS_API_KEY;
  try {
    await assert.rejects(getOtpFromInbox("e@x"), /HUMANLESS_API_KEY/);
  } finally {
    if (saved) process.env.HUMANLESS_API_KEY = saved;
  }
});
