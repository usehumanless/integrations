# Humanless: log in past a 2FA prompt (authenticator, email or SMS)

A browser-use agent signs in to a site and, when it asks for a second factor, calls one tool for the code. Unlike an
inbox-only template, it covers three code types: authenticator-app TOTP, email OTP / magic link, and SMS to a
receive-only number (or SMS forwarded from a number you own).

- Use it on logins you own or are authorized to use. The authenticator, inbox or number is set up once per login.
- No account needed to try: without `HUMANLESS_API_KEY` it mints a free 1-hour sandbox key that works on the demo app only.
- Real sites: [get a key](https://usehumanless.com/signup?utm_source=browser-use&utm_medium=template&utm_campaign=browser-use-template) (free tier: email + authenticator; SMS numbers are paid).
- Unattended payer-portal logins (Availity, Optum, UHC): [how it works](https://usehumanless.com/?utm_source=browser-use&utm_medium=template&utm_campaign=browser-use-template).

```bash
cp .env.example .env && uv run main.py
```
