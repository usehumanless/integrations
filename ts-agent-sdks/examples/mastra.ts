/**
 * Mastra example.  OPENAI_API_KEY=... npx tsx examples/mastra.ts
 * (Uses HUMANLESS_API_KEY if set, otherwise a free sandbox key.)
 */
import { Agent } from "@mastra/core/agent";
import { createTool } from "@mastra/core/tools";
import { z } from "zod";
import { humanlessMastraTools } from "@usehumanless/ai-tools/mastra";
import { ACME_STEPS, ACME_TASK, INSTRUCTIONS, humanlessKey, submitAcmeForm } from "./shared.js";

const submitAcme = createTool({
  id: "submit_acme_form",
  description: "Submit a form of the demo Acme app and return the resulting page text.",
  inputSchema: z.object({ step: z.enum(ACME_STEPS), email: z.string(), code: z.string().optional() }),
  execute: async ({ step, email, code }) => submitAcmeForm(step, email, code),
});

const agent = new Agent({
  id: "signup-tester",
  name: "Signup tester",
  instructions: INSTRUCTIONS,
  model: process.env.MASTRA_MODEL ?? "openai/gpt-5.6-luna",
  tools: { ...humanlessMastraTools({ apiKey: await humanlessKey() }), submit_acme_form: submitAcme },
});

const result = await agent.generate(ACME_TASK, { maxSteps: 15 });
console.log(result.text);
