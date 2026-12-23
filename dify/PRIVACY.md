The plugin sends a bearer key, identity IDs and applicable email, expiry,
approval and timing parameters to api.usehumanless.com over HTTPS.
[Humanless privacy policy](https://usehumanless.com/privacy).

The sign-in check reads login and session metadata for the chosen identity
in memory, matches the requested site locally and emits two booleans.
It does not request passwords or browser state. Credential validation
discards the identity listing. Email checks can receive sensitive messages
in memory and emit only status, receipt time and message type. Creation
returns the identity ID, email address and expiry.

Dify may retain workflow inputs and outputs, including the site origin.
Use authorized accounts and never enter credentials in the origin field.
The plugin has no separate storage, logging or analytics.
