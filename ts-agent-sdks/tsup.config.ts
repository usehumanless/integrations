import { defineConfig } from "tsup";
export default defineConfig({
  entry: ["src/index.ts", "src/ai-sdk.ts", "src/mastra.ts", "src/openai-agents.ts"],
  format: ["esm"],
  dts: true,
  clean: true,
  sourcemap: true,
  target: "node20",
  external: ["ai", "@mastra/core", "@openai/agents", "zod", "humanless"],
});
