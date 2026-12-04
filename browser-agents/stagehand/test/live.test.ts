/**
 * Live end-to-end: real Stagehand v4, real local Chrome, real Humanless sandbox, the Acme demo app. The LLM is the
 * scripted ClientLLM (test/scripted-llm.ts), so no model key is needed. Run: HUMANLESS_LIVE=1 npm test
 * Sandbox keys are limited to 5/hour per IP; reuse one with HUMANLESS_SANDBOX_KEY=hl_live_...
 */
import { localBrowser, Stagehand } from "@browserbasehq/stagehand";
import { describe, expect, it } from "vitest";
import { createSandboxKey, HumanlessKit, signUpWithHumanless } from "../src/index.js";
import { scriptedLLM } from "./scripted-llm.js";

const live = process.env.HUMANLESS_LIVE === "1";

describe.skipIf(!live)("live: Stagehand + Humanless on the Acme demo", () => {
  it("signs up, verifies the emailed code and turns on 2FA", async () => {
    const key = process.env.HUMANLESS_SANDBOX_KEY ?? (await createSandboxKey()).key;
    const humanless = new HumanlessKit({ apiKey: key });
    const prompts: string[] = [];
    const browser = await localBrowser.launch({ headless: true });
    try {
      const stagehand = await Stagehand.create({
        browser,
        model: scriptedLLM((req) => prompts.push(JSON.stringify(req.messages))),
      });
      try {
        const [page] = await browser.context.pages();
        const result = await signUpWithHumanless(stagehand, page, humanless, { url: "https://api.usehumanless.com/demo/acme" });
        if (process.env.DEBUG_SCRIPT) console.log(prompts.slice(-2).map((p) => p.slice(-1500)).join("\n----\n"));
        expect(result.email).toMatch(/@usehumanless\.com$/);
        expect(result.authenticatorId).toBeTruthy();
        expect(result.confirmation).toMatch(/all set/i);
        expect(result.confirmation).toMatch(/two-factor authentication turned on/i);
        // the email and codes went through Stagehand variables: the "LLM" was asked about %email% / %code%
        expect(prompts.some((p) => p.includes("%email%"))).toBe(true);
        expect(prompts.some((p) => p.includes("%code%"))).toBe(true);
      } finally {
        await stagehand.close();
      }
    } finally {
      await humanless.cleanup();
      await browser.close();
    }
    expect(humanless.created).toEqual([]);
  });
});
