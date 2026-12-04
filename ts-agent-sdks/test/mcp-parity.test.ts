/** Names, titles and descriptions must equal the Humanless MCP server's (snapshot in ../mcp-tools.json). */
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { z } from "zod";
import { createHumanlessToolDefs, MCP_TOOLS, TOOL_NAMES } from "../src/index.js";

const snapshotPath = fileURLToPath(new URL("../../mcp-tools.json", import.meta.url));
const snapshot = existsSync(snapshotPath)
  ? (JSON.parse(readFileSync(snapshotPath, "utf8")) as { tools: { name: string; title: string; description: string; params: Record<string, string> }[] })
  : null;

describe.skipIf(!snapshot)("parity with the MCP server", () => {
  it("has the same tools, titles, descriptions and parameter descriptions", () => {
    expect([...TOOL_NAMES]).toEqual(snapshot!.tools.map((t) => t.name));
    const defs = createHumanlessToolDefs({ apiKey: "hl_test" });
    for (const t of snapshot!.tools) {
      const d = defs.find((x) => x.name === t.name)!;
      expect(d.title).toBe(t.title);
      expect(d.description).toBe(t.description);
      expect(MCP_TOOLS[t.name as keyof typeof MCP_TOOLS].params).toEqual(t.params);
      const schema = z.toJSONSchema(d.inputSchema) as { properties: Record<string, { description?: string }> };
      for (const [param, prop] of Object.entries(schema.properties)) expect(prop.description, `${t.name}.${param}`).toBe(t.params[param]);
    }
  });
});
