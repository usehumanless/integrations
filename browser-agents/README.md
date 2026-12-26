# Humanless for browser agents

Identity for AI agents: runnable templates that give browser agents a real inbox, parsed email codes / magic links
and TOTP 2FA through [Humanless](https://usehumanless.com/?utm_source=gh-integrations-browser-agents&utm_medium=readme), for apps you own or are authorized to test:

| folder | framework | what | package |
| --- | --- | --- | --- |
| [`browser-use/`](browser-use) | browser-use 1.0 (Python) | Humanless as `@tools.action` custom actions, or every Humanless MCP tool via `HumanlessMCP`; Playwright example passing email-code + TOTP 2FA ([`mcp_login.py`](browser-use/examples/mcp_login.py)); sign-in-past-2FA example for your own site ([`login_2fa.py`](browser-use/examples/login_2fa.py)) | `humanless-browser-use` (PyPI) |
| [`stagehand/`](stagehand) | Stagehand v4 (TypeScript) | `HumanlessKit` + `signUpWithHumanless` flow with `act`/`extract` | `humanless-stagehand` (npm) |
| [`browserless/`](browserless) | Browserless (Playwright/Puppeteer, TS) | drop-in `getOtpFromInbox()` for the [email-OTP login example](https://docs.browserless.io/examples/email-otp), zero deps | `humanless-browserless` (npm) |
| [`skyvern-bridge/`](skyvern-bridge) | Skyvern | HTTP bridge implementing Skyvern's `totp_url` contract | `humanless-skyvern-bridge` (PyPI) |

The Stagehand, browser-use and Skyvern templates run against the public Acme demo app (`https://api.usehumanless.com/demo/acme`) with a free 1-hour sandbox
key: `curl -X POST https://api.usehumanless.com/v1/sandbox/keys`. Each folder has its own README, tests and an
`UPSTREAM_PR.md` with a PR-ready description for the framework's repo.

> **Use policy.** Use Humanless only for apps and accounts you own or are authorized to use or test. Never create
> bulk or fake accounts, and never use it to get around someone else's verification.
