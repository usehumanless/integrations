# Give each browser test its own agent identity

Provision a temporary Humanless identity with email and TOTP for each worker.
Check its status, expiry and authenticator channel before submitting the demo
signup form. Assert both the browser confirmation and the arrival of an email
classified as a one-time code. A plain welcome email cannot satisfy the test.

Only the email address goes to the browser. Keep the sandbox key, authenticator
seed and message out of traces. Provisioning TOTP does not enroll it with a site.
For repeat runs against your own app, use a dedicated authorized identity and
check its expiry before deciding to reuse it.

## Run locally

Use Node.js 24.8 or newer. From this directory, run

```sh
npm ci
npx playwright-core install chromium
npm test
```

The test opens the public Humanless demo in a browser. It needs internet access and no account or model key. The example requests a 15-minute lifetime and checks the returned expiry. Sandbox addresses only receive mail from the demo. If the demo returns HTTP 429, wait before retrying.
