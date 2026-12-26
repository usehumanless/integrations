/**
 * Tool names, titles and descriptions of the Humanless remote MCP server (https://api.usehumanless.com/mcp),
 * copied verbatim from its production tools/list so an agent sees the same tools over MCP and in this package.
 * test/mcp-parity.test.ts checks this file against ../mcp-tools.json.
 */
export const MCP_TOOLS = {
  create_verification_identity: {
    title: "Create verification identity",
    description:
      "Create a disposable identity for testing sign-up, login or 2FA on an app you own or are authorized to test. Returns an email address (channel \"email\"), a phone number that receives SMS (channel \"sms\", needs credits or an SMS plan) and/or a TOTP secret to enroll as an authenticator app (channel \"totp\"). Each identity lives up to 24 hours (ttl_seconds). Use the returned identity_id with wait_for_verification_code. Delete it with delete_verification_identity when finished. If the identity will receive codes from a major consumer platform (Google, Apple, Microsoft, Meta, Amazon, ...) because it is the OWNER'S OWN account or test account there, pass declared_platforms (e.g. [\"google\"]); otherwise those codes can pause the identity pending an abuse review. Never declare accounts the owner is not entitled to use.",
    params: {
      channels: "Which channels to provision. Default [\"email\"].",
      ttl_seconds: "How long the identity lives before it expires. Defaults to the server default.",
      domain: "Email domain to use. Omit unless told to use a specific domain.",
      declared_platforms: "Consumer platforms (watch-list ids such as google, apple, microsoft, meta, amazon) on which this identity is the account owner's OWN account or test account. Only with an account-wide key. Omit for your own apps.",
    },
  },
  wait_for_verification_code: {
    title: "Wait for verification code",
    description:
      "Block until the next email or SMS arrives for an identity, then return the extracted OTP code and/or magic link (shown as \"OTP: <code>\" / \"Magic link: <url>\"). Call it right after submitting the form that sends the code; do not sleep first. Each message is returned once. If nothing arrives before the timeout the result says so (not an error) and you can simply call again. Pass since_unix_ms (a time just before you triggered the message) to also catch a message that arrived before you started waiting.",
    params: {
      identity_id: "identity_id returned by create_verification_identity.",
      channel: "Only wait for this channel. Default \"any\".",
      timeout_seconds: "Seconds to wait (default 30, max 60).",
      since_unix_ms: "Only return messages received at or after this Unix time in milliseconds.",
    },
  },
  get_totp_code: {
    title: "Get TOTP code",
    description:
      "Return the current authenticator (TOTP) code for an identity created with the \"totp\" channel, and how many seconds it stays valid. If seconds_remaining is very low, wait for it to roll over and call again. If the identity has imported authenticators (enroll_authenticator), pass authenticator_id or issuer to get the code of that one.",
    params: {
      identity_id: "identity_id returned by create_verification_identity.",
      authenticator_id: "An imported authenticator (from list_authenticators).",
      issuer: "Pick the imported authenticator by issuer, e.g. \"GitHub\".",
    },
  },
  enroll_authenticator: {
    title: "Enroll authenticator",
    description:
      "Save a TOTP authenticator (the 2FA \"authenticator app\" setup) for an identity, on an account you own or are authorized to test. Pass exactly one of: otpauth_uri (otpauth://totp/...), secret (the base32 setup key shown under \"can't scan the code?\", with optional issuer/label/digits/period/algorithm) or qr_image_base64 (a PNG/JPEG screenshot of the QR code, at most 2 MB). Returns authenticator_id and the current code to type into the site's confirmation field. The secret is stored encrypted and is never shown again: later codes come from get_authenticator_code. If the site then shows backup/recovery codes, save them with store_backup_codes.",
    params: {
      identity_id: "identity_id the authenticator belongs to.",
      otpauth_uri: "otpauth://totp/Issuer:account?secret=...&issuer=...",
      secret: "Base32 setup key (spaces and lower case are fine).",
      qr_image_base64: "Base64 PNG or JPEG of the QR code (a data: URL is fine), at most 2 MB.",
      issuer: "Service name, e.g. \"GitHub\" (taken from the URI/QR code when omitted).",
      label: "Account name, e.g. the email address used on the site.",
      algorithm: "With secret only: SHA1, SHA256 or SHA512 (any case, SHA-256 is fine). Default SHA1.",
      digits: "With secret only. Default 6.",
      period: "With secret only. Seconds per code, default 30.",
    },
  },
  list_authenticators: {
    title: "List authenticators",
    description:
      "List the authenticators enrolled on an identity (issuer, label, parameters, backup codes left). Never shows secrets.",
    params: {
      identity_id: "identity_id to list.",
    },
  },
  get_authenticator_code: {
    title: "Get authenticator code",
    description:
      "Return the current code of an imported authenticator (pick it by authenticator_id, or by issuer when only one matches) and how many seconds it stays valid. Near the end of a period next_code is included too.",
    params: {
      identity_id: "identity_id the authenticator belongs to.",
      authenticator_id: "From enroll_authenticator or list_authenticators.",
      issuer: "Alternative to authenticator_id, e.g. \"GitHub\".",
    },
  },
  store_backup_codes: {
    title: "Store backup codes",
    description:
      "Save the backup / recovery codes a site shows when 2FA is turned on, for one authenticator. Replaces any codes stored before. They are stored encrypted; use_backup_code hands them out one at a time.",
    params: {
      identity_id: "identity_id the authenticator belongs to.",
      authenticator_id: "From enroll_authenticator.",
      codes: "The backup codes, in the order shown.",
    },
  },
  use_backup_code: {
    title: "Use backup code",
    description:
      "Take the next unused backup code of an authenticator and mark it used (each code is handed out once). Only use it when an authenticator code is not accepted or the site asks for a recovery code.",
    params: {
      identity_id: "identity_id the authenticator belongs to.",
      authenticator_id: "From list_authenticators.",
    },
  },
  revoke_authenticator: {
    title: "Revoke authenticator",
    description:
      "Remove an imported authenticator from an identity (e.g. one enrolled by mistake, or a duplicate that makes issuer lookups ambiguous). Its secret and backup codes are destroyed and cannot be recovered. Safe to call more than once. Turn 2FA off at the site first if the account must stay usable.",
    params: {
      identity_id: "identity_id the authenticator belongs to.",
      authenticator_id: "From enroll_authenticator or list_authenticators.",
    },
  },
  delete_verification_identity: {
    title: "Delete verification identity",
    description:
      "Delete an identity when you are done with it (frees a slot under the plan's active-identity limit). Its email address stops receiving mail. Safe to call more than once.",
    params: {
      identity_id: "identity_id returned by create_verification_identity.",
    },
  },
  list_identities: {
    title: "List identities",
    description:
      "List the identities this API key can use, newest first: email address, phone, channels, status and expiry. Use it to find an existing identity (for example one the account owner gave you) instead of creating a new one. Pass include_ended to also see deleted/expired identities, and cursor (the previous next_cursor) for the next page.",
    params: {
      include_ended: "Also list deleted and expired identities. Default false.",
      limit: "Page size (default 50, max 200).",
      cursor: "next_cursor from the previous call, for the next page.",
    },
  },
} as const;
