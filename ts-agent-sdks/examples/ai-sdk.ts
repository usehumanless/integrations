/**
 * Vercel AI SDK example.  OPENAI_API_KEY=... npx tsx examples/ai-sdk.ts
 * (Uses HUMANLESS_API_KEY if set, otherwise a free sandbox key.)
 */
import { generateText, stepCountIs, tool } from "ai";
import { openai } from "@ai-sdk/openai";
import { z } from "zod";
import { humanlessTools } from "@usehumanless/ai-tools/ai-sdk";
import { ACME_STEPS, ACME_TASK, INSTRUCTIONS, humanlessKey, submitAcmeForm } from "./shared.js";

const result = await generateText({
  model: openai(process.env.OPENAI_MODEL ?? "gpt-5.6-luna"),
  system: INSTRUCTIONS,
  tools: {
    ...humanlessTools({ apiKey: await humanlessKey() }),
    submit_acme_form: tool({
      description: "Submit a form of the demo Acme app and return the resulting page text.",
      inputSchema: z.object({ step: z.enum(ACME_STEPS), email: z.string(), code: z.string().optional() }),
      execute: ({ step, email, code }) => submitAcmeForm(step, email, code),
    }),
  },
  stopWhen: stepCountIs(15),
  prompt: ACME_TASK,
});

for (const step of result.steps) for (const c of step.toolCalls) console.log("tool:", c.toolName);
console.log(result.text);
