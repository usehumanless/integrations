/**
 * Humanless tools for Mastra (`@mastra/core`):
 *
 *   import { Agent } from "@mastra/core/agent";
 *   import { humanlessMastraTools } from "@usehumanless/ai-tools/mastra";
 *   const agent = new Agent({ id: "signup-tester", name: "Signup tester", instructions, model, tools: humanlessMastraTools() });
 */
import { createTool } from "@mastra/core/tools";
import { createHumanlessToolDefs, type HumanlessToolName, type HumanlessToolsOptions } from "./core.js";

export type HumanlessMastraTool = ReturnType<typeof createTool>;
export type HumanlessMastraTools = Partial<Record<HumanlessToolName, HumanlessMastraTool>>;

/** A record of Mastra tools (keyed by tool id) for an Agent's `tools`. */
export function humanlessMastraTools(opts: HumanlessToolsOptions = {}): HumanlessMastraTools {
  const out: HumanlessMastraTools = {};
  for (const d of createHumanlessToolDefs(opts)) {
    out[d.name] = createTool({
      id: d.name,
      description: d.description,
      inputSchema: d.inputSchema,
      execute: async (input, context) => d.run(input as never, context?.abortSignal),
    }) as unknown as HumanlessMastraTool;
  }
  return out;
}

export type { HumanlessToolsOptions, HumanlessToolName } from "./core.js";
