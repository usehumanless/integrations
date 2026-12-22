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
