/** A mocked fetch: routes "METHOD /path" to handlers and records every request. */
export interface Recorded {
  method: string;
  path: string;
  query: Record<string, string>;
  body: unknown;
  auth: string | null;
}
export type Handler = (req: Recorded) => { status?: number; body?: unknown; headers?: Record<string, string> };

export function fakeApi(routes: Record<string, Handler | Handler[]>) {
  const calls: Recorded[] = [];
  const queues = new Map<string, Handler[]>();
  for (const [k, v] of Object.entries(routes)) queues.set(k, Array.isArray(v) ? [...v] : [v]);
  const fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(typeof input === "string" ? input : input instanceof URL ? input.href : input.url);
    const method = (init?.method ?? "GET").toUpperCase();
    const headers = new Headers(init?.headers);
    const req: Recorded = {
      method,
      path: url.pathname,
      query: Object.fromEntries(url.searchParams),
      body: typeof init?.body === "string" ? JSON.parse(init.body) : undefined,
      auth: headers.get("authorization"),
    };
    calls.push(req);
    const key = `${method} ${url.pathname}`;
    const q = queues.get(key);
    if (!q || q.length === 0) {
      return new Response(JSON.stringify({ error: { code: "route_not_found", message: `no mock for ${key}` } }), { status: 404 });
    }
    const h = q.length > 1 ? q.shift()! : q[0];
    const r = h(req);
    return new Response(r.body === undefined ? "" : JSON.stringify(r.body), {
      status: r.status ?? 200,
      headers: { "content-type": "application/json", ...r.headers },
    });
  }) as typeof globalThis.fetch;
  return { fetch, calls };
}

export const IDENTITY = {
  identity_id: "idn_123",
  channels: ["email", "totp"],
  email: "sbx-abc@inbox.usehumanless.com",
  phone: null,
  totp_secret: "JBSWY3DPEHPK3PXP",
  status: "active",
  expires_at: "2026-12-04T13:00:00.000Z",
  created_at: "2026-12-04T12:00:00.000Z",
  ended_at: null,
};

export const message = (over: Record<string, unknown> = {}) => ({
  type: "otp",
  code: "482913",
  url: null,
  channel: "email",
  sender: "demo@usehumanless.com",
  subject: "Your Acme verification code",
  received_at: "2026-12-04T12:00:05.000Z",
  raw_snippet: "Your code is 482913",
  ...over,
});
