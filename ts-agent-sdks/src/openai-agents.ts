/**
 * Humanless tools for the OpenAI Agents SDK for JavaScript (`@openai/agents`):
 *
 *   import { Agent, run } from "@openai/agents";
 *   import { humanlessAgentTools } from "@usehumanless/ai-tools/openai-agents";
 *   const agent = new Agent({ name: "Signup tester", instructions, tools: humanlessAgentTools() });
 *   await run(agent, "...");
 */
import { tool, type FunctionTool } from "@openai/agents";
import { createHumanlessToolDefs, type HumanlessToolsOptions } from "./core.js";

/** An array of function tools for an Agent's `tools`. Results are JSON strings. */
export function humanlessAgentTools(opts: HumanlessToolsOptions = {}): FunctionTool<any, any, string>[] {
  return createHumanlessToolDefs(opts).map(
    (d) =>
      tool({
        name: d.name,
        description: d.description,
        parameters: d.inputSchema,
        execute: async (input, _ctx, details) => JSON.stringify(await d.run(input as never, details?.signal)),
      }) as unknown as FunctionTool<any, any, string>,
  );
}

export type { HumanlessToolsOptions, HumanlessToolName } from "./core.js";
