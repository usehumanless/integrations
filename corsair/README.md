# Humanless for Corsair

Check how an agent can sign in to an authorized site, or check email delivery. Copy [humanless.ts](humanless.ts) into your project.
Install `corsair@0.2.173` and `zod@4`. For a single test project set
HUMANLESS_API_KEY to a [read-only test key](https://app.usehumanless.com/?via=corsair).

```ts
import { createCorsair } from "corsair";
import { humanless } from "./humanless";

const client = createCorsair({
  plugins: [humanless({ key: process.env.HUMANLESS_API_KEY })],
});

export function checkSignIn(identityId: string) {
  return client.humanless.api.identities.signInOptions({
    identityId, origin: "https://portal.example.org",
  });
}

export function checkEmail(identityId: string, sinceMs: number) {
  return client.humanless.api.inboxes.delivery({ identityId, sinceMs });
}
```

Before a daily export, check `hasSession` and `hasLogin` for the portal.
If neither exists, ask the owner to connect the account. A stored session
can still be revoked. The adapter compares origins locally using Humanless
metadata and never requests passwords or cookies. Use an HTTPS origin
without credentials, paths or query parameters.

For email delivery, record `Date.now()` before triggering the send. Use the inbox UUID and that
timestamp for each retry. Expect received with receivedAt, timeout after ten
seconds, or approval_pending if the owner needs to act. Delivery alone does
not identify the sender.

For multiple tenants omit the key option and use the connected account's
key store. A key passed directly overrides account lookup for every request.
