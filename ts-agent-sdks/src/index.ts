/**
 * @usehumanless/ai-tools: ready-made Humanless tools for agent frameworks.
 *
 *   Vercel AI SDK:        import { humanlessTools } from "@usehumanless/ai-tools/ai-sdk";
 *   Mastra:               import { humanlessMastraTools } from "@usehumanless/ai-tools/mastra";
 *   OpenAI Agents (JS):   import { humanlessAgentTools } from "@usehumanless/ai-tools/openai-agents";
 *
 * This entry point has no framework imports: it exposes the framework-agnostic definitions.
 */
export { MCP_TOOLS } from "./mcp-tools.js";
export {
  TOOL_NAMES,
  WAIT_DEFAULT_TIMEOUT_S,
  WAIT_MAX_TIMEOUT_S,
  createHumanlessToolDefs,
  errorResult,
  type HumanlessClientLike,
  type HumanlessToolDef,
  type HumanlessToolName,
  type HumanlessToolsOptions,
  type ToolResult,
} from "./core.js";
