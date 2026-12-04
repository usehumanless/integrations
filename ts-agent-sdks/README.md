# @usehumanless/ai-tools

Ready-made [Humanless](https://usehumanless.com) tools for TypeScript agent frameworks:

- **Vercel AI SDK** (`ai` v7): `tool()` with zod schemas
- **Mastra** (`@mastra/core` v1): `createTool()`
- **OpenAI Agents SDK for JS** (`@openai/agents`): `tool()` (strict JSON schema)

Humanless gives AI agents an identity for apps you own or are allowed to test: email inboxes whose OTP codes and magic links arrive already parsed, TOTP codes, imported authenticator apps (from a QR code or otpauth:// URI) with backup codes, scoped per-agent keys and an audit log. The tools are thin wrappers over the [`humanless`](https://www.npmjs.com/package/humanless) SDK.

> **Use policy.** Use Humanless only for apps and accounts you own or are authorized to use or test. Never use it to create accounts in bulk, to make fake accounts, or to get around someone else's verification.

## Tools

| Tool | What it does |
|---|---|
| `create_identity` | New identity with an email inbox (and optionally a built-in TOTP secret). Returns `identity_id`, `email`. |
| `wait_for_code` | Waits for the next email with a one-time code and returns the parsed `code`. |
| `wait_for_link` | Waits for the next email with a magic/verification link and returns its `url`. |
| `get_totp_code` | Current 2FA code: the identity's own TOTP, or an imported authenticator (`authenticator_id` / `issuer`). |
| `enroll_authenticator` | Imports a site's authenticator 2FA from an `otpauth_uri`, base32 `secret` or `qr_image`, plus optional `backup_codes`. Returns `current_code` to confirm setup. |
| `delete_identity` | Deletes an identity you are done with. |
| `list_identities` | Lists identities this key can use (paged). |

Every tool returns a JSON object. Success has `ok: true`. Failures are **returned, not thrown**, as `{ ok: false, error: { code, message, status?, retry_after_seconds? } }`, so the model can read them and react (for example to a `timeout` or `plan_limit`). Every result also has `now_ms`, the time of the call; pass it as `since_ms` to a wait tool before you trigger the next send to make the wait race-free.

Secrets stay out of the model's context. Imported authenticator secrets are never returned by the API, and an identity's own `totp_secret` is left out unless you set `exposeTotpSecrets: true`.

## Install

```sh
npm i @usehumanless/ai-tools zod
# plus the framework you use:
npm i ai            # Vercel AI SDK
npm i @mastra/core  # Mastra
npm i @openai/agents  # OpenAI Agents SDK
```

ESM only, Node 22+. Set `HUMANLESS_API_KEY`, or pass `apiKey`. To try it free with no account, mint a 1-hour sandbox key with `curl -s -X POST https://api.usehumanless.com/v1/sandbox/keys`. Sandbox keys are email/TOTP only and receive mail only from the demo app at https://api.usehumanless.com/demo/acme.

## Vercel AI SDK

```ts
import { generateText, stepCountIs } from "ai";
import { openai } from "@ai-sdk/openai";
import { humanlessTools } from "@usehumanless/ai-tools/ai-sdk";

const { text } = await generateText({
  model: openai("gpt-5.6-luna"),
  tools: { ...humanlessTools(), ...yourBrowserTools },
  stopWhen: stepCountIs(15),
  prompt: "Sign up to my staging app at https://staging.example.com with a new identity and verify the email.",
});
```

`humanlessTools()` returns a `ToolSet` keyed by tool name, so it works with `generateText`, `streamText` and `ToolLoopAgent`.

## Mastra

```ts
import { Agent } from "@mastra/core/agent";
import { humanlessMastraTools } from "@usehumanless/ai-tools/mastra";

const agent = new Agent({
  id: "signup-tester",
  name: "Signup tester",
  instructions: "You test sign-up flows of apps we own.",
  model: "openai/gpt-5.6-luna",
  tools: { ...humanlessMastraTools() },
});
const res = await agent.generate("Create an identity and wait for the code from staging.", { maxSteps: 15 });
```

## OpenAI Agents SDK (JS)

```ts
import { Agent, run } from "@openai/agents";
import { humanlessAgentTools } from "@usehumanless/ai-tools/openai-agents";

const agent = new Agent({
  name: "Signup tester",
  instructions: "You test sign-up flows of apps we own.",
  tools: humanlessAgentTools(),
});
const result = await run(agent, "Create an identity and wait for the code from staging.");
```

The tools use strict mode: optional inputs are sent by the model as `null`, which the SDK turns into "not given".

## Options

All three factories take the same options:

```ts
humanlessTools({
  apiKey: process.env.HUMANLESS_API_KEY,   // default
  baseUrl: "https://api.usehumanless.com", // or HUMANLESS_BASE_URL; a trailing /v1 is fine
  client: new Humanless({ apiKey }),        // or bring your own SDK client
  tools: ["create_identity", "wait_for_code", "get_totp_code"], // expose a subset (e.g. no delete)
  defaultWaitSeconds: 60,                   // wait_for_code / wait_for_link default
  maxWaitSeconds: 300,                      // most the model may ask for
  exposeTotpSecrets: false,                 // include an identity's own TOTP secret in results
  fetch,                                    // custom fetch (tests, proxies)
});
```

For a framework this package does not cover, `createHumanlessToolDefs(options)` from `@usehumanless/ai-tools` returns the plain definitions (`name`, `description`, zod `inputSchema`, `run(input, signal)`).

Give agents a scoped key where you can: an identity-scoped key (`hl.createKey({ scope: "identities", identity_ids, agent_name })`) limits an agent to its own identities and shows its name in the audit log.

## Examples

`examples/` has one runnable script per framework. Each agent signs up to the demo Acme app: email code, then authenticator 2FA, then deletes its identity. They use `HUMANLESS_API_KEY` if set, otherwise a free sandbox key.

```sh
npm run build
OPENAI_API_KEY=... npx tsx examples/ai-sdk.ts
OPENAI_API_KEY=... npx tsx examples/mastra.ts
OPENAI_API_KEY=... npx tsx examples/openai-agents.ts
```

## Development

```sh
npm test            # mocked fetch: core tools + each framework's tool loop
npm run test:live   # real API: sandbox key + demo Acme app (set HUMANLESS_SANDBOX_KEY to reuse a key)
npm run typecheck && npm run build
```

## License

MIT
