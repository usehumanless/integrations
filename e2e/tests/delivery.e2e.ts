import { expect, test } from 'e2e';

const base = 'https://api.usehumanless.com/v1';

async function post(path: string, body: object, key?: string) {
  const response = await fetch(base + path, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(key ? { Authorization: `Bearer ${key}` } : {}),
    },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(30000),
  });
  if (!response.ok) throw new Error(`POST ${path} failed (${response.status})`);
  return response.json();
}

test('the signup form delivers an email to a new inbox', async ({ app, screen }) => {
  await app.open('/demo/acme');
  // Skip the sample message so it can't satisfy the delivery assertion.
  const demo = await post('/sandbox/keys', { starter: false });
  if (!demo.sandbox || !demo.key) throw new Error('Expected a sandbox key');
  const inbox = await post('/identities', { channels: ['email'], ttl_seconds: 900 }, demo.key);

  await screen.getByRole('textbox', { name: 'Work email' }).fill(inbox.email);
  await screen.getByRole('button', { name: 'Send verification code' }).click();
  await expect(screen.getByRole('heading', { name: 'Check your inbox' })).toBeVisible();

  const receipt = await fetch(
    `${base}/identities/${inbox.identity_id}/wait?channel=email&timeout=20`,
    { headers: { Authorization: `Bearer ${demo.key}` }, signal: AbortSignal.timeout(30000) },
  );
  expect(receipt.status).toBe(200);
  expect((await receipt.json()).channel).toBe('email');
});
