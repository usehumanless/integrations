/**
 * Stagehand + Humanless: sign up on the Acme demo app, verify the emailed code and turn on 2FA.
 *
 *   STAGEHAND_MODEL=openai/gpt-5.4-mini OPENAI_API_KEY=... npm run example
 *   STAGEHAND_MODEL=anthropic/<model> ANTHROPIC_API_KEY=... npm run example
 *   BROWSERBASE_API_KEY=... (optional) runs the browser on Browserbase instead of local Chrome.
 *
 * Humanless: uses HUMANLESS_API_KEY if set, else mints a free 1-hour sandbox key (it only receives the demo's mail).
 * Use Humanless only for apps and accounts you own or are authorized to use or test.
 */
import { browserbase, localBrowser, Stagehand } from "@browserbasehq/stagehand";
import { createSandboxKey, HumanlessKit, signUpWithHumanless } from "../src/index.js";

const DEMO_URL = "https://api.usehumanless.com/demo/acme";

const modelName = process.env.STAGEHAND_MODEL as `openai/${string}` | `anthropic/${string}` | `google/${string}` | undefined;
if (!modelName) throw new Error("Set STAGEHAND_MODEL (e.g. openai/gpt-5.4-mini) and that provider's API key");
const apiKey =
  process.env.STAGEHAND_MODEL_API_KEY ??
  (modelName.startsWith("openai/") ? process.env.OPENAI_API_KEY : modelName.startsWith("anthropic/") ? process.env.ANTHROPIC_API_KEY : process.env.GOOGLE_API_KEY);

const humanless = new HumanlessKit({
  apiKey:
    process.env.HUMANLESS_API_KEY ?? (
      await createSandboxKey({ utmSource: "gh-integrations", utmMedium: "example", page: "/stagehand/acme-signup" })
    ).key,
});

const browser = process.env.BROWSERBASE_API_KEY
  ? await browserbase.launch({ apiKey: process.env.BROWSERBASE_API_KEY })
  : await localBrowser.launch({ headless: process.env.HEADLESS !== "0" });
try {
  const stagehand = await Stagehand.create({ browser, model: { modelName, apiKey } });
  try {
    const [page] = await browser.context.pages();
    const result = await signUpWithHumanless(stagehand, page, humanless, { url: DEMO_URL });
    console.log(result);
  } finally {
    await stagehand.close();
  }
} finally {
  await humanless.cleanup(); // delete every inbox this run created
  await browser.close();
}
