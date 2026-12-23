import { defineMcpClientConnection } from "eve/connections";

export default defineMcpClientConnection({
  url: "https://api.usehumanless.com/mcp",
  description: "Manage authorized agent identities and check authenticator and passkey enrollment with user approval.",
  headers: () => {
    const key = process.env.HUMANLESS_API_KEY?.trim();
    if (!key) throw new Error("Set HUMANLESS_API_KEY before connecting.");
    return { Authorization: `Bearer ${key}` };
  },
  tools: {
    allow: [
      "create_verification_identity", "list_identities", "delete_verification_identity",
      "list_authenticators", "list_passkeys",
    ],
  },
  approval: () => "user-approval",
});
