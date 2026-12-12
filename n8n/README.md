# n8n-nodes-humanless

**Identity for AI agents.** An [n8n](https://n8n.io) community node for [Humanless](https://usehumanless.com/?utm_source=n8n-nodes-humanless&utm_medium=readme). It gives your workflows and AI agents disposable email inboxes with parsed OTP codes and magic links, TOTP secrets, authenticator import (QR code, otpauth:// URI or setup key) with backup codes, and per-agent scoped API keys with an audit log.

[Installation](#installation) · [Credentials](#credentials) · [Operations](#operations) · [Example](#example-workflow) · [Use policy](#use-policy) · [Development](#development) · [Publishing and n8n verification](#publishing-and-n8n-verification)

## Use policy

Use Humanless, and this node, **only for apps and accounts you own or are authorized to use or test**. Never use it to create bulk or fake accounts, or to bypass the verification of services you do not control.

## Installation

In n8n: **Settings → Community Nodes → Install**, enter `n8n-nodes-humanless`, accept the risk prompt and install. See the [community nodes installation guide](https://docs.n8n.io/integrations/community-nodes/installation/).

Self-hosted with npm (queue mode or a custom image):

```bash
cd ~/.n8n/nodes && npm install n8n-nodes-humanless
```

The package has **no runtime dependencies**. Every HTTP call goes through n8n's own `httpRequestWithAuthentication` helper.

## Credentials

Create a **Humanless API** credential:

| Field    | Value                                                                                            |
| -------- | ------------------------------------------------------------------------------------------------ |
| API Key  | A Humanless API key (`hl_live_...`): an account key or a per-agent scoped key from the dashboard |
| Base URL | `https://api.usehumanless.com` (the default)                                                     |

The key is sent as `Authorization: Bearer <key>`. **Test** calls `GET /v1/identities?limit=1`.

To try the node for free, mint a 1-hour **sandbox key** (no account needed):

```bash
curl -X POST https://api.usehumanless.com/v1/sandbox/keys
```

Sandbox keys can create up to 5 email/TOTP identities, and those identities only receive mail from the demo app at <https://api.usehumanless.com/demo/acme>.

Scoped agent keys are limited by their permissions (`create`, `read`, `delete`, `totp`) and identities. Calls a key may not make fail with a `forbidden` error.

## Operations

| Resource      | Operation                      | API call                                                        | Output                                                                                                                                                                                                               |
| ------------- | ------------------------------ | --------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Identity      | **Create**                     | `POST /v1/identities`                                           | `identity_id`, `email`, `totp_secret`, `expires_at`, ... Channels: Email, TOTP. Optional TTL, email domain and Declared Platforms (only for the owner's own accounts on major consumer platforms)                    |
| Identity      | **Delete**                     | `DELETE /v1/identities/:id`                                     | `{ identity_id, status: "deleted" }` (idempotent)                                                                                                                                                                    |
| Identity      | **Get**                        | `GET /v1/identities/:id`                                        | The identity                                                                                                                                                                                                         |
| Identity      | **Get Many**                   | `GET /v1/identities` (follows `next_cursor`)                    | One item per identity. Return All / Limit, status filter (Active / All)                                                                                                                                              |
| Message       | **Wait for Code**              | long-polls `GET /v1/identities/:id/wait`                        | The message with the parsed OTP `code`, plus `sender`, `subject`, `received_at`, `raw_snippet`                                                                                                                       |
| Message       | **Wait for Link**              | long-polls `GET /v1/identities/:id/wait`                        | The message with the parsed magic-link `url`                                                                                                                                                                         |
| Message       | **Wait for Verification Code** | long-polls `GET /v1/identities/:id/wait`                        | The next message, with the parsed `code` and/or `url` (same as the MCP tool `wait_for_verification_code`)                                                                                                            |
| TOTP          | **Get Code**                   | `GET /v1/identities/:id/totp`                                   | `code`, `seconds_remaining` (and `next_code` near the end of a period). Optional authenticator ID or issuer to pick an imported authenticator                                                                        |
| Authenticator | **Enroll**                     | `POST /v1/identities/:id/authenticators` (+ `.../backup_codes`) | `authenticator_id`, `current_code` to confirm the site's 2FA setup, `identity_expires_at`, `warning`. Source: otpauth:// URI, setup key, or a QR image from a binary field. Optional backup codes are stored with it |

Each operation matches a tool of the [Humanless MCP server](https://usehumanless.com/docs?utm_source=n8n-nodes-humanless&utm_medium=readme), so an agent sees the same names everywhere. When you add the node as a tool on an AI Agent node, name it after the MCP tool:

| Operation                            | MCP tool                                        |
| ------------------------------------ | ----------------------------------------------- |
| Identity → Create                    | `create_verification_identity`                  |
| Identity → Delete                    | `delete_verification_identity`                  |
| Identity → Get Many                  | `list_identities`                               |
| Message → Wait for Verification Code | `wait_for_verification_code`                    |
| TOTP → Get Code                      | `get_totp_code` / `get_authenticator_code`      |
| Authenticator → Enroll               | `enroll_authenticator` (+ `store_backup_codes`) |

Wait for Code and Wait for Link behave like the official SDK's `waitForCode` / `waitForLink`. They re-poll on the server's 60-second rounds until the **Timeout** you set (default 60 s), and they skip messages without a code or link, such as a welcome email. Options:

- **Received After**: a time taken just _before_ you trigger the send (for example `{{ $now.minus(5, 'seconds').toISO() }}`). It makes the wait race-free and repeatable. Without it, the oldest unconsumed message is returned and consumed.
- **Channel**: Any (default) or Email.
- **Error on Timeout**: turn it off to output `{ "timed_out": true }` instead of failing.

API errors become n8n `NodeApiError`s whose message starts with the Humanless error code, for example `plan_limit: ...`, `sandbox_restricted: ...` or `forbidden: ...`. **Continue On Fail** is supported. The node is `usableAsTool`, so AI Agent nodes can call it as a tool.

## Example workflow

Sign up to your own app, verify the email, then turn on 2FA:

1. **Humanless** → Identity → Create (Channels: Email).
2. **HTTP Request** (or a browser automation node) → submit your app's sign-up form with `{{ $json.email }}`.
3. **Humanless** → Message → Wait for Code. Identity ID: `{{ $('Humanless').item.json.identity_id }}`; Received After: `{{ $now.minus(10, 'seconds').toISO() }}`.
4. Submit `{{ $json.code }}` to your app.
5. **Humanless** → Authenticator → Enroll with the otpauth:// URI or QR image your app shows; submit `{{ $json.current_code }}`.
6. Later logins: **Humanless** → TOTP → Get Code (Authenticator ID from step 5).
7. **Humanless** → Identity → Delete when finished.

## Development

Requirements: Node.js 20.19+ or 22.12+ (the `@n8n/node-cli` toolchain uses `require(esm)`).

```bash
npm install
npm run dev          # starts n8n at http://localhost:5678 with this node hot-reloaded
npm run build        # n8n-node build -> dist/
npm run lint         # n8n-node lint (strict mode, n8n Cloud rules)
npm run typecheck    # node sources + tests
npm test             # unit tests (mocked n8n execution context)
npm run test:live    # end-to-end against the real API with a self-minted sandbox key
                     # (minting is rate-limited per IP: set HUMANLESS_SANDBOX_KEY to reuse one)
```

The live test runs the whole demo flow: it creates an identity, signs up at the demo app, waits for the code, verifies it, enrolls the demo app's authenticator from its otpauth URI, confirms 2FA, reads TOTP codes, lists identities and deletes the identity.

Tests are written as `.mts` files. The n8n ESLint config lints every `**/*.ts` file and strict mode forbids changing it, and tests are not shipped (`files: ["dist"]`), so this keeps them out of the community-node rules.

## Publishing and n8n verification

The project follows the official [n8n-nodes-starter](https://github.com/n8n-io/n8n-nodes-starter) layout and toolchain (`@n8n/node-cli`, strict mode, `n8nNodesApiVersion: 1`).

**Provenance requirement:** since **May 1, 2026**, n8n requires community nodes to be **published from GitHub Actions with an npm provenance attestation**. A package published from a laptop with `npm publish` will not be accepted for verification. `.github/workflows/publish.yml` (from the starter) does this. Workflows only run from the **repository root**, so if this folder lives inside a monorepo, move `.github/` to the root of the repository that publishes the package (or publish from a dedicated `n8n-nodes-humanless` repository):

1. Create the GitHub repository and push this folder as its root.
2. On npmjs.com, add a **Trusted Publisher** for the package: GitHub Actions, that owner/repo, workflow `publish.yml`. For the very first publish of a new package name, npm may require the package to exist first. In that case, set a granular `NPM_TOKEN` secret once, then switch to OIDC.
3. Release with `npm run release`. It lints, builds, bumps the version, updates the changelog, commits, tags and pushes. The tag push runs `publish.yml`, which publishes with `--provenance` (`id-token: write`).

Other verification requirements this package already meets:

- Package name starts with `n8n-nodes-` and has the `n8n-community-node-package` keyword.
- MIT license.
- No runtime dependencies (`n8n-workflow` is a peer dependency only).
- Passes `n8n-node lint` in strict mode with n8n Cloud rules: no restricted globals, no hardcoded secrets, themed light/dark icons, and only categories from the community list.
- Credentials use `password` fields and have a credential test.

Then submit the package in the [n8n Creator Portal](https://creators.n8n.io/nodes) ([requirements](https://docs.n8n.io/integrations/creating-nodes/deploy/submit-community-nodes/)).

## Resources

- Humanless docs: <https://usehumanless.com/docs?utm_source=n8n-nodes-humanless&utm_medium=readme> · OpenAPI: <https://usehumanless.com/openapi.json>
- Humanless remote MCP server (for MCP-capable agents): `https://api.usehumanless.com/mcp`
- n8n community nodes: <https://docs.n8n.io/integrations/#community-nodes>

## License

[MIT](LICENSE.md)
