# Humanless integrations

Identity for AI agents: [Humanless](https://usehumanless.com/?utm_source=gh-integrations&utm_medium=readme) gives an agent disposable email inboxes with parsed OTP codes and magic links, TOTP codes and imported authenticator apps, for testing sign-up, login and 2FA on apps you own or are authorized to test.

This repository holds the framework integrations. The agent SDK packages use the same names and descriptions as the [Humanless MCP server](https://usehumanless.com/docs?utm_source=gh-integrations&utm_medium=readme) (`create_verification_identity`, `wait_for_verification_code`, `get_totp_code`, `enroll_authenticator`, `delete_verification_identity`, ...). [`mcp-tools.json`](mcp-tools.json) is a snapshot of the server's `tools/list`, and the SDK tests check their tools against it.

| Folder | Package | Framework |
|---|---|---|
| [`ts-agent-sdks`](ts-agent-sdks) | [`@usehumanless/ai-tools`](https://www.npmjs.com/package/@usehumanless/ai-tools) (npm) | Vercel AI SDK, Mastra, OpenAI Agents SDK (JS) |
| [`python-agent-frameworks`](python-agent-frameworks) | `humanless-agent-tools`, `langchain-humanless`, `llama-index-tools-humanless`, `crewai-humanless` (PyPI) | LangChain, LlamaIndex, CrewAI |
| [`agno`](agno) | Python example | Agno agent tool for saved session and login availability |
| [`n8n`](n8n) | `n8n-nodes-humanless` (npm, published from [usehumanless/n8n-nodes-humanless](https://github.com/usehumanless/n8n-nodes-humanless)) | n8n |
| [`browser-agents/browser-use`](browser-agents/browser-use) | `humanless-browser-use` (PyPI) | browser-use 1.0 |
| [`browser-agents/stagehand`](browser-agents/stagehand) | template / helper | Stagehand v4 |
| [`browser-agents/skyvern-bridge`](browser-agents/skyvern-bridge) | `humanless-skyvern-bridge` (PyPI) | Skyvern `totp_url` |

## Agent sign-in workflows

- [Dify](dify) checks saved sessions and logins by site, provisions temporary email identities with optional owner approval and reports verification status.
- [Hermes Agent](hermes) checks saved sign-in options and email delivery for an existing identity.
- [Corsair](corsair) checks saved sign-in options and email delivery through the connected account.
- [Vercel Eve](eve) manages agent identities and checks authenticator and passkey enrollment with approval on each call.

SDKs: [humanless-js](https://github.com/usehumanless/humanless-js), [humanless-python](https://github.com/usehumanless/humanless-python). MCP server: [usehumanless/mcp](https://github.com/usehumanless/mcp).

## Use policy

Use Humanless only for apps you own or are authorized to test. Never create bulk or fake accounts, and never use it to get around someone else's verification.

## License

MIT
