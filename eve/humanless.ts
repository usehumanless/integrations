import { defineMcpClientConnection } from "eve/connections";

export default defineMcpClientConnection({
  url: "https://api.usehumanless.com/mcp",
  description: "Manage isolated identities for staging tests you are authorized to run.",
  headers: () => {
    const key = process.env.HUMANLESS_API_KEY?.trim();
    if (!key) throw new Error("Set HUMANLESS_API_KEY before connecting.");
    return { Authorization: `Bearer ${key}` };
  },
  tools: {
    allow: ["create_verification_identity", "list_identities", "delete_verification_identity"],
  },
  approval: () => "user-approval",
});
