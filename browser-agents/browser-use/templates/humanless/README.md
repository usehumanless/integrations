# Humanless: clear 2FA in browser-use (authenticator, email, SMS)

A 2FA screen kills a browser-use agent at 3am and wakes a human to paste a code into Slack. This template wires
[Humanless](https://usehumanless.com/?utm_source=humanless-browser-use&utm_medium=readme) over MCP so the agent
fetches the code in one tool call and finishes the login on payer, insurance, supplier, logistics, or tax portals
(Availity, Optum, UHC, Coupa, Ariba).

Unlike inbox-only templates, it handles every second factor in one tool set:
- **Authenticator app (TOTP):** encrypted secret stored once; agent calls `get_authenticator_code` / `get_totp_code`.
- **Email OTP & magic links:** dedicated inbox per login; parsed code or link returned on arrival.
- **SMS:** dedicated US receive-only number ($5/30d + $0.10/SMS) or forwarded SMS from a number you own when a portal
  blocks VoIP.
- **Optional approvals & audit log:** hold sensitive codes for a human tap before the agent sees them.

## Try it in 60 seconds (no Humanless account)

```bash
cp .env.example .env
# Add BROWSER_USE_API_KEY (or your LLM key).
# Leave HUMANLESS_API_KEY blank to mint a free 1-hour sandbox key (demo app only).
uv run --env-file .env main.py
```

## Wire a real portal

1. **Get an API key:** [sign up free](https://usehumanless.com/signup?utm_source=humanless-browser-use&utm_medium=readme) —
   25 email/TOTP identities/mo (up to 3 authenticators) free; dedicated US SMS from $5/30d + $0.10/SMS PAYG, or forward
   from your own Twilio/Telnyx number or phone.
2. **Connect the portal once:** create one identity per portal login in the dashboard (or send your client a one-time
   setup link) and attach its authenticator QR, 2FA email, or SMS number.
3. **Run unattended:** set `HUMANLESS_API_KEY`, `LOGIN_URL`, `LOGIN_USERNAME`, and `LOGIN_PASSWORD` in `.env`, then run
   `uv run --env-file .env main.py`.

**Guides:** [browser-use 2FA guide](https://usehumanless.com/guides/browser-use-2fa?utm_source=humanless-browser-use&utm_medium=readme) ·
[Payer portal MFA (Availity, Optum, UHC, Aetna)](https://usehumanless.com/guides/payer-portal-mfa-ai-agents?utm_source=humanless-browser-use&utm_medium=readme)

**Want us to wire your hardest portal?** Live in 48 hours or you don't pay, then $1,500/mo — email
`founder@usehumanless.com`.

## Use policy

Use Humanless only for apps and accounts you own or are authorized to use or test. Never create bulk or fake accounts,
and never use it to get around verification. Full terms: [usehumanless.com/terms](https://usehumanless.com/terms).
