# Humanless for Eve

Copy [humanless.ts](humanless.ts) into your Eve project's connections
directory. Tested with Eve 1.24.0.

Set HUMANLESS_API_KEY in the server environment using a [dedicated test key](https://app.usehumanless.com/?via=eve).
Use a separate project per trust boundary. Every session in the project
shares this key. Keep it out of prompts and source control.

Ask Eve to list test identities. Review the approval prompt before allowing
the call. The connection allows listing, creating and deleting identities.
Creation can use credits. Deletion retires the selected identity. Check the
ID before approving. Use synthetic test data only.

## Check enrollment before a scheduled run

Ask Eve whether a designated test identity has a passkey for your staging
portal or an enrolled authenticator. Approve the identity lookup, confirm the
exact identity UUID, then allow only the relevant metadata call. Use
`list_passkeys` with the portal's RP ID or `list_authenticators` for enrolled
issuers. These tools may expose account labels to the model. They do not
reveal private keys or generate codes. An entry does not prove a sign-in
will succeed.

Both metadata tools require the Humanless `totp` permission, which also
authorizes sensitive operations outside Eve. Use a dedicated, identity-scoped
key where available and omit those two tools if the project only needs
inventory. Keep the explicit allowlist and approval policy.
