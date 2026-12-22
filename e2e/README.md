# Test email delivery after signup

A confirmation screen only tells you the form submitted. This test also checks that an email arrived in a fresh Humanless sandbox inbox. It skips the default sample message, waits up to 20 seconds for delivery and checks the channel without logging the message.

## Run locally

Use Node.js 24.8 or newer. From this directory, run

```sh
npm ci
npx playwright-core install chromium
npm test
```

The test opens the public Humanless demo in a browser. It needs internet access and no account or model key. The inbox expires after 15 minutes. Sandbox addresses only receive mail from the demo. If the demo returns HTTP 429, wait before retrying.
