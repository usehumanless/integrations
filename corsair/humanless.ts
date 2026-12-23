import { AuthMissingError, type CorsairPlugin, type CorsairPluginContext } from "corsair/core";
import { z } from "zod";

const schema = { version: "1.0.0", entities: {} } as const;
const authConfig = { api_key: {} } as const;
type Options = { authType: "api_key" };
type Context = CorsairPluginContext<typeof schema, Options, undefined, typeof authConfig>;
const input = z.object({ identityId: z.string().uuid(), sinceMs: z.number().int().min(1e12).max(9999999999999) });
const output = z.discriminatedUnion("status", [
  z.object({ status: z.literal("received"), receivedAt: z.string().datetime({ offset: true }) }),
  z.object({ status: z.literal("timeout") }),
  z.object({ status: z.literal("approval_pending") }),
]);

const signInInput = z.object({
  identityId: z.string().uuid(),
  origin: z.string().regex(/^https:\/\/[a-zA-Z0-9.-]+(?::[0-9]{1,5})?\/?$/),
});
const signInOutput = z.object({ hasSession: z.boolean(), hasLogin: z.boolean() });
const metadata = z.array(z.object({ origin: z.string() }));

const endpoints = {
  identities: {
    async signInOptions(ctx: Context, args: z.input<typeof signInInput>): Promise<z.output<typeof signInOutput>> {
      const { identityId, origin } = signInInput.parse(args);
      if (!ctx.key) throw new AuthMissingError("humanless", "api_key");
      const site = new URL(origin).origin;
      async function hasSaved(kind: "sessions" | "logins") {
        const url = new URL(`https://api.usehumanless.com/v1/identities/${identityId}/${kind}`);
        const response = await fetch(url, {
          headers: { Authorization: `Bearer ${ctx.key}` },
          redirect: "error",
          signal: AbortSignal.timeout(10000),
        });
        if (response.status !== 200) throw new Error(`Humanless returned HTTP ${response.status}`);
        const data = await response.json().catch(() => null);
        const rows = metadata.safeParse(data?.[kind]);
        if (!rows.success) throw new Error("Invalid Humanless metadata");
        return rows.data.some(row => row.origin === site);
      }
      return { hasSession: await hasSaved("sessions"), hasLogin: await hasSaved("logins") };
    },
  },
  inboxes: {
    async delivery(ctx: Context, args: z.input<typeof input>): Promise<z.output<typeof output>> {
      const { identityId, sinceMs } = input.parse(args);
      if (!ctx.key) throw new AuthMissingError("humanless", "api_key");
      const url = new URL(`https://api.usehumanless.com/v1/identities/${identityId}/wait`);
      url.search = new URLSearchParams({ channel: "email", since: String(sinceMs), timeout: "10" }).toString();
      const response = await fetch(url, {
        headers: { Authorization: `Bearer ${ctx.key}` },
        redirect: "error",
        signal: AbortSignal.timeout(15000),
      });
      if (response.status === 408) return { status: "timeout" };
      if (response.status === 202) return { status: "approval_pending" };
      if (response.status !== 200) throw new Error(`Humanless returned HTTP ${response.status}`);
      const message = await response.json();
      const receipt = output.safeParse({ status: "received", receivedAt: message?.received_at });
      if (message?.channel !== "email" || !receipt.success || receipt.data.status !== "received"
          || Date.parse(receipt.data.receivedAt) < sinceMs) throw new Error("Invalid Humanless receipt");
      return receipt.data;
    },
  },
};

type Plugin = CorsairPlugin<"humanless", typeof schema, typeof endpoints, {}, Options, "api_key", typeof authConfig>;

export function humanless(options: { key?: string } = {}): Plugin {
  return {
    id: "humanless",
    schema,
    authConfig,
    options: { authType: "api_key" },
    endpoints,
    endpointMeta: {
      "identities.signInOptions": { riskLevel: "read", description: "Check saved session and login availability for one authorized site." },
      "inboxes.delivery": { riskLevel: "read", description: "Check staging email delivery after a given time." } },
    endpointSchemas: {
      "identities.signInOptions": { input: signInInput, output: signInOutput },
      "inboxes.delivery": { input, output } },
    keyBuilder: async (ctx) => {
      const key = options.key ?? await ctx.keys?.get_api_key();
      if (!key) throw new AuthMissingError("humanless", "api_key");
      return key;
    },
  };
}
