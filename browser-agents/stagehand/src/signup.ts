/**
 * The sign-up flow: Stagehand drives the page with natural language (act / extract), Humanless supplies the inbox,
 * the emailed code and the 2FA code. Codes and the email address go through Stagehand `variables`, so the LLM only
 * ever sees `%email%` / `%code%`, never the values.
 */
import type { Page, Stagehand } from "@browserbasehq/stagehand";
import { z } from "zod";
import type { HumanlessKit } from "./humanless.js";

export interface SignUpSteps {
  /** act() instruction that types the email. Must contain %email%. */
  typeEmail: string;
  submitEmail: string;
  /** Must contain %code%. */
  typeEmailCode: string;
  submitEmailCode: string;
  /** extract() instruction that reads the otpauth:// URI of the 2FA QR code. Set to null if the site has no 2FA step. */
  readOtpauthUri: string | null;
  /** Must contain %code%. */
  typeTotpCode: string;
  submitTotpCode: string;
  /** extract() instruction that reads the final confirmation. */
  readConfirmation: string;
}

/** Instructions that work on the Humanless Acme demo app (https://api.usehumanless.com/demo/acme). */
export const ACME_STEPS: SignUpSteps = {
  typeEmail: "type %email% into the email field",
  submitEmail: "click the 'Send verification code' button",
  typeEmailCode: "type %code% into the verification code field",
  submitEmailCode: "click the 'Verify email' button",
  readOtpauthUri: "the otpauth:// URI shown under the authenticator QR code",
  typeTotpCode: "type %code% into the authenticator code field",
  submitTotpCode: "click the 'Turn on 2FA' button",
  readConfirmation: "the heading and status message confirming the result",
};

export interface SignUpResult {
  email: string;
  identityId: string;
  authenticatorId: string | null;
  confirmation: string;
}

/** act() a submit, then wait (up to 10 s) for the navigation it starts to finish, so the next step sees the new page. */
async function submit(stagehand: Stagehand, page: Page, instruction: string): Promise<void> {
  const before = await page.url();
  await stagehand.act(instruction);
  await page
    .waitForFunction((url: string) => location.href !== url && document.readyState === "complete", before, { timeout: 10_000 })
    .catch(() => {}); // same-URL / SPA forms: carry on
}

export async function signUpWithHumanless(
  stagehand: Stagehand,
  page: Page,
  humanless: HumanlessKit,
  opts: { url: string; steps?: SignUpSteps; timeoutSeconds?: number },
): Promise<SignUpResult> {
  const steps = opts.steps ?? ACME_STEPS;
  const inbox = await humanless.createInbox();

  await page.goto(opts.url);
  await stagehand.act(steps.typeEmail, { variables: { email: inbox.email } });
  const since = Date.now(); // just before the click that sends the code
  await submit(stagehand, page, steps.submitEmail);

  const code = await humanless.waitForEmailCode(inbox.identityId, { since, timeoutSeconds: opts.timeoutSeconds });
  await stagehand.act(steps.typeEmailCode, { variables: { code } });
  await submit(stagehand, page, steps.submitEmailCode);

  let authenticatorId: string | null = null;
  if (steps.readOtpauthUri) {
    const { data } = await stagehand.extract(steps.readOtpauthUri, z.object({ otpauthUri: z.string() }));
    const otpauthUri = data.otpauthUri.trim();
    if (!otpauthUri.startsWith("otpauth://")) throw new Error(`Expected an otpauth:// URI, got ${JSON.stringify(otpauthUri.slice(0, 40))}`);
    const enrolled = await humanless.enrollAuthenticator(inbox.identityId, { otpauthUri });
    authenticatorId = enrolled.authenticatorId;
    const totp =
      enrolled.secondsRemaining >= 5 ? enrolled.code : await humanless.freshAuthenticatorCode(inbox.identityId, enrolled.authenticatorId);
    await stagehand.act(steps.typeTotpCode, { variables: { code: totp } });
    await submit(stagehand, page, steps.submitTotpCode);
  }

  const { data } = await stagehand.extract(steps.readConfirmation, z.object({ confirmation: z.string() }));
  return { email: inbox.email, identityId: inbox.identityId, authenticatorId, confirmation: data.confirmation };
}
