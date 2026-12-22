# Humanless for Corsair

Check whether a staging email arrived without putting its contents in a
workflow result. Copy [humanless.ts](humanless.ts) into your project.
Install `corsair@0.2.173` and `zod@4`. For a single test project set
HUMANLESS_API_KEY to a [read-only test key](https://app.usehumanless.com/?via=corsair).

```ts
import { createCorsair } from "corsair";
import { humanless } from "./humanless";

const client = createCorsair({
  plugins: [humanless({ key: process.env.HUMANLESS_API_KEY })],
});

export function checkEmail(identityId: string, sinceMs: number) {
  return client.humanless.api.inboxes.delivery({ identityId, sinceMs });
}
```

Record `Date.now()` before triggering the send. Use the inbox UUID and that
timestamp for each retry. Expect received with receivedAt, timeout after ten
seconds, or approval_pending if the owner needs to act. Delivery alone does
not identify the sender.

For multiple tenants omit the key option and use the connected account's
key store. A key passed directly overrides account lookup for every request.
