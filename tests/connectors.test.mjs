import { test } from "node:test";
import assert from "node:assert/strict";
import { createCorsair } from "corsair";
import { humanless } from "../corsair/humanless.ts";
import eve from "../eve/humanless.ts";

test("Eve requires a key and asks before every tool", () => {
  const previous = process.env.HUMANLESS_API_KEY;
  try {
    delete process.env.HUMANLESS_API_KEY;
    assert.throws(() => eve.headers(), /HUMANLESS_API_KEY/);
    process.env.HUMANLESS_API_KEY = "fixture";
    assert.deepEqual(eve.headers(), { Authorization: "Bearer fixture" });
    assert.equal(eve.url, "https://api.usehumanless.com/mcp");
    assert.deepEqual([...eve.tools.allow].sort(), [
      "create_verification_identity", "delete_verification_identity",
      "list_authenticators", "list_identities", "list_passkeys",
    ]);
    for (const toolName of [...eve.tools.allow, "unknown"]) {
      assert.equal(eve.approval({ toolName }), "user-approval");
    }
  } finally {
    if (previous === undefined) delete process.env.HUMANLESS_API_KEY;
    else process.env.HUMANLESS_API_KEY = previous;
  }
});

test("Corsair routes a delivery check without leaking the message", async (t) => {
  const c = createCorsair({plugins: [humanless({ key: "fixture" })]});
  const args = { identityId: "00000000-0000-4000-8000-000000000001", sinceMs: 1700000000000 };
  let status = 200;
  const call = t.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(url.origin, "https://api.usehumanless.com");
    assert.equal(url.searchParams.get("since"), String(args.sinceMs));
    assert.equal(options.headers.Authorization, "Bearer fixture");
    assert.equal(options.redirect, "error");
    return Response.json({ channel: "email", code: "private", received_at: "2026-01-01T00:00:00Z" }, {status});
  });
  const delivery = c.humanless.api.inboxes.delivery;
  await assert.rejects(delivery({...args, identityId: "../keys"}));
  assert.equal(call.mock.callCount(), 0);
  assert.deepEqual(await delivery(args), { status: "received", receivedAt: "2026-01-01T00:00:00Z" });
  status = 202;
  assert.deepEqual(await delivery(args), { status: "approval_pending" });
  status = 408;
  assert.deepEqual(await delivery(args), { status: "timeout" });
});

test("Corsair matches only the requested origin and emits two flags", async (t) => {
  const c = createCorsair({plugins: [humanless({ key: "fixture" })]});
  const check = c.humanless.api.identities.signInOptions;
  const args = { identityId: "00000000-0000-4000-8000-000000000001", origin: "https://app.example.org" };
  const call = t.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(url.origin, "https://api.usehumanless.com");
    assert.equal(options.redirect, "error");
    if (url.pathname === `/v1/identities/${args.identityId}/sessions`) {
      return Response.json({sessions: [{origin: args.origin, extra: "private"}]});
    }
    assert.equal(url.pathname, `/v1/identities/${args.identityId}/logins`);
    return Response.json({logins: [{origin: args.origin + ".other.net", username: "private"}]});
  });
  await assert.rejects(check({...args, origin: "https://user@app.example.org"}));
  assert.equal(call.mock.callCount(), 0);
  assert.deepEqual(await check(args), {hasSession: true, hasLogin: false});
  call.mock.mockImplementation(async () => new Response(null, {status: 403}));
  await assert.rejects(check(args), /403/);
});
