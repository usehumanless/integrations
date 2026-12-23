# Humanless for Dify

Before an agent starts a browser task, check which sign-in options are
available for its identity. Dify can route the task without reading passwords
or browser cookies.

Install the package, allow HTTPS to api.usehumanless.com and configure a
[Humanless API key](https://app.usehumanless.com/?via=dify). Use read access
for checks and add create access only to provision identities. Credential
validation reads and discards one page of identities (limit 1). Restrict
the workflow to identities and sites you are authorized to use.

## Example workflow for a returning agent

A daily invoice export runs at https://portal.example.org. Pass the existing
Humanless identity UUID and that exact HTTPS origin to **Check saved sign-in
options**. Route the JSON result in an If/Else node.

- If `has_session` is true, ask your authorized browser worker to try the
  saved session. The portal may have revoked it, so verify the signed-in state.
- Otherwise, if `has_login` is true, route to your approved sign-in worker.
- If neither is available, ask the operator to connect the account.

The tool compares origins locally against Humanless metadata. It never visits
the portal or performs the sign-in. See [saved logins and sessions](https://usehumanless.com/docs/saved-logins).

## New identities and email verification

1. Run **Create an agent email identity** once. Enable owner approval to
   hold parsed codes and sign-in links for review in Humanless. The identity
   lasts one hour and uses plan allowance or [credits](https://usehumanless.com/pricing).
   Avoid automatic retries on creation.
2. Give the email address to your staging app. Record Unix milliseconds just
   before triggering the email. Pass that value as `since_ms` with the returned
   `identity_id` to **Check email verification status**.
3. On `approval_pending`, wait for the owner. On `timeout`, retry the same
   boundary. Stop on HTTP 429. On `received`, inspect `received_at` and,
   when present, `message_type` (otp, magic_link or raw). Delivery does not
   establish that the user signed in. Use one inbox per parallel flow.

[API reference](https://usehumanless.com/docs/api.md) ·
[Source](https://github.com/usehumanless/integrations/tree/workflow-connectors/dify) · hello@usehumanless.com
