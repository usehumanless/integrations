/**
 * OpenAI Agents SDK (JS) example.  OPENAI_API_KEY=... npx tsx examples/openai-agents.ts
 * (Uses HUMANLESS_API_KEY if set, otherwise a free sandbox key.)
 */
import { Agent, run, tool } from "@openai/agents";
import { z } from "zod";
import { humanlessAgentTools } from "@usehumanless/ai-tools/openai-agents";
import { ACME_STEPS, ACME_TASK, INSTRUCTIONS, humanlessKey, submitAcmeForm } from "./shared.js";

const submitAcme = tool({
  name: "submit_acme_form",
  description: "Submit a form of the demo Acme app and return the resulting page text.",
  parameters: z.object({ step: z.enum(ACME_STEPS), email: z.string(), code: z.string().nullable() }),
  execute: async ({ step, email, code }) => submitAcmeForm(step, email, code ?? undefined),
});

const agent = new Agent({
  name: "Signup tester",
  instructions: INSTRUCTIONS,
  tools: [...humanlessAgentTools({ apiKey: await humanlessKey() }), submitAcme],
});

const result = await run(agent, ACME_TASK, { maxTurns: 15 });
console.log(result.finalOutput);
