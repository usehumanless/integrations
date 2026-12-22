# Email delivery checks for Hermes

Use this with a staging inbox you control. Install from the catalog with
`hermes plugins install humanless` once listed, or copy this directory to
your profile's plugins/humanless folder. Set HUMANLESS_API_KEY through the
active Hermes profile and restart Hermes. Prefer a read-only key scoped to
one test identity. The plugin uses requests from Hermes.

Record Unix milliseconds just before your app sends a test message. Ask
Hermes to run humanless_email_delivery with that since_ms and the inbox
identity_id. For parallel tests give each worker a different inbox.

The plugin calls GET /v1/identities/{id}/wait at api.usehumanless.com with
your bearer key, inbox UUID, email filter, start time and 10-second timeout.
The API can return the full message. Only received_at and status reach the
agent. No message or credentials are saved by the plugin. A timeout means
no matching message yet. Retry the same timestamp for the same send.
If approval_pending, wait for the owner. Stop on HTTP 429. Delivery alone
does not prove which sender sent the message. No inbox creation or sending.
Existing inboxes are subject to [plan limits](https://usehumanless.com/pricing).

Run `python -m unittest discover -s tests` from this directory for offline checks.
