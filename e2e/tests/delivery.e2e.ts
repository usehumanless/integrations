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

test('an isolated agent identity receives a signup challenge', async ({ app, screen }) => {
  await app.open('/demo/acme');
  // Skip the sample message so it can't satisfy the delivery assertion.
  const demo = await post('/sandbox/keys', { starter: false });
  if (!demo.sandbox || !demo.key) throw new Error('Expected a sandbox key');
  const inbox = await post('/identities', { channels: ['email', 'totp'], ttl_seconds: 900 }, demo.key);

  // Only assert non-sensitive metadata. A failed test must not dump the identity.
  expect(inbox.status).toBe('active');
  expect(inbox.channels.includes('totp')).toBe(true);
  expect(Date.parse(inbox.expires_at)).toBeGreaterThan(Date.now());

  await screen.getByRole('textbox', { name: 'Work email' }).fill(inbox.email);
  await screen.getByRole('button', { name: 'Send verification code' }).click();
  await expect(screen.getByRole('heading', { name: 'Check your inbox' })).toBeVisible();

  const receipt = await fetch(
    `${base}/identities/${inbox.identity_id}/wait?channel=email&timeout=20`,
    { headers: { Authorization: `Bearer ${demo.key}` }, signal: AbortSignal.timeout(30000) },
  );
  expect(receipt.status).toBe(200);
  const message = await receipt.json();
  expect(message.channel).toBe('email');
  expect(message.type).toBe('otp');
});
