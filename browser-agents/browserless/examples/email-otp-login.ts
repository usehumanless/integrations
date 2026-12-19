// Browserless "Log In via Email OTP" (https://docs.browserless.io/examples/email-otp) with the stub filled in.
// BROWSERLESS_TOKEN=... HUMANLESS_API_KEY=... LOGIN_URL=... LOGIN_EMAIL=... node examples/email-otp-login.ts
// LOGIN_EMAIL must be a Humanless inbox (or set HUMANLESS_IDENTITY_ID). Only for accounts you own or may test.
import { chromium } from "playwright-core";
import { getOtpFromInbox } from "../src/index.ts";

const email = process.env.LOGIN_EMAIL!;
const browser = await chromium.connectOverCDP(`wss://production-sfo.browserless.io?token=${process.env.BROWSERLESS_TOKEN}`);
try {
  const context = browser.contexts()[0]!;
  const page = await context.newPage();
  await page.goto(process.env.LOGIN_URL ?? "https://app.example.com/login", { waitUntil: "networkidle" });
  await page.fill('input[type="email"]', email);
  const since = Date.now(); // only accept a code sent after this click
  await page.click('button[type="submit"]');
  await page.waitForSelector('input[name="otp"], input[autocomplete="one-time-code"]');
  const otp = await getOtpFromInbox(email, { since });
  await page.fill('input[name="otp"], input[autocomplete="one-time-code"]', otp);
  await page.click('button[type="submit"]');
  await page.waitForLoadState("networkidle");
  console.log("logged in:", page.url());
} finally {
  await browser.close();
}
