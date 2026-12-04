/**
 * Humanless tools for the Vercel AI SDK (`ai`):
 *
 *   import { generateText, stepCountIs } from "ai";
 *   import { humanlessTools } from "@usehumanless/ai-tools/ai-sdk";
 *   await generateText({ model, tools: humanlessTools(), stopWhen: stepCountIs(10), prompt: "..." });
 */
import { tool, type Tool } from "ai";
import { createHumanlessToolDefs, type HumanlessToolName, type HumanlessToolsOptions, type ToolResult } from "./core.js";

export type HumanlessAiSdkTools = Partial<Record<HumanlessToolName, Tool<any, ToolResult>>>;

/** A ToolSet (keyed by tool name) to pass as `tools` to generateText / streamText / ToolLoopAgent. */
export function humanlessTools(opts: HumanlessToolsOptions = {}): HumanlessAiSdkTools {
  const out: HumanlessAiSdkTools = {};
  for (const d of createHumanlessToolDefs(opts)) {
    out[d.name] = tool({
      description: d.description,
      inputSchema: d.inputSchema,
      execute: (input, { abortSignal }) => d.run(input, abortSignal),
    });
  }
  return out;
}

export type { HumanlessToolsOptions, HumanlessToolName } from "./core.js";
