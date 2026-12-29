/**
 * Live end-to-end test against the real Humanless API, using a free 1-hour sandbox key that the test mints
 * itself (no secrets needed) Set HUMANLESS_SANDBOX_KEY to reuse an existing sandbox key.. Opt in with HUMANLESS_LIVE=1. Sandbox identities only receive mail from the
 * Humanless demo app (https://api.usehumanless.com/demo/acme), which this test uses to trigger a code.
 */
import { afterAll, beforeAll, describe, expect, it } from 'vitest';
import type { IDataObject, IExecuteFunctions, IHttpRequestOptions } from 'n8n-workflow';
import { Humanless } from '../nodes/Humanless/Humanless.node';

const BASE = process.env.HUMANLESS_BASE_URL ?? 'https://api.usehumanless.com';
const live = process.env.HUMANLESS_LIVE === '1';

function liveContext(apiKey: string, params: IDataObject): IExecuteFunctions {
	return {
		getInputData: () => [{ json: {} }],
		getNode: () => ({
			id: 'n1',
			name: 'Humanless',
			type: 'n8n-nodes-humanless.humanless',
			typeVersion: 1,
			position: [0, 0],
			parameters: {},
		}),
		continueOnFail: () => false,
		getNodeParameter: (name: string, _i: number, fallback?: unknown) =>
			name in params ? params[name] : fallback,
		getCredentials: async () => ({ apiKey, baseUrl: BASE }),
		helpers: {
			// Same contract n8n's httpRequestWithAuthentication follows for these options.
			httpRequestWithAuthentication: async (_cred: string, req: IHttpRequestOptions) => {
				const url = new URL(String(req.url));
				for (const [k, v] of Object.entries(req.qs ?? {})) url.searchParams.set(k, String(v));
				const res = await fetch(url, {
					method: req.method,
					headers: {
						...(req.headers as Record<string, string>),
						authorization: `Bearer ${apiKey}`,
						...(req.body ? { 'content-type': 'application/json' } : {}),
					},
					body: req.body ? JSON.stringify(req.body) : undefined,
					signal: AbortSignal.timeout(req.timeout ?? 30_000),
				});
				const text = await res.text();
				let body: unknown = text;
				try {
					body = text ? JSON.parse(text) : {};
				} catch {
					/* raw */
				}
				return { statusCode: res.status, body, headers: Object.fromEntries(res.headers) };
			},
		},
	} as unknown as IExecuteFunctions;
}

describe.runIf(live)('live (sandbox key)', () => {
	const node = new Humanless();
	let apiKey = '';
	const created: string[] = [];
	const run = async (params: IDataObject) =>
		(await node.execute.call(liveContext(apiKey, params)))[0].map((o) => o.json);

	beforeAll(async () => {
		// Reuse a sandbox key if given (minting is rate-limited per IP), otherwise mint one.
		if (process.env.HUMANLESS_SANDBOX_KEY) {
			apiKey = process.env.HUMANLESS_SANDBOX_KEY;
			return;
		}
		const sb = await fetch(`${BASE}/v1/sandbox/keys`, { method: 'POST' });
		if (sb.status !== 201) {
			throw new Error(
				`Could not mint a sandbox key (HTTP ${sb.status}); set HUMANLESS_SANDBOX_KEY to reuse one`,
			);
		}
		apiKey = ((await sb.json()) as { key: string }).key;
	});

	afterAll(async () => {
		for (const id of created)
			await run({ resource: 'identity', operation: 'delete', identityId: id }).catch(() => {});
	});

	const form = (path: string, fields: Record<string, string>) =>
		fetch(`${BASE}/demo/acme/${path}`, {
			method: 'POST',
			headers: { 'content-type': 'application/x-www-form-urlencoded' },
			body: new URLSearchParams(fields),
		});

	it('full demo flow: create -> wait for code -> verify -> enroll authenticator (QR URI) -> confirm 2FA -> TOTP -> list -> delete', async () => {
		const [identity] = await run({
			resource: 'identity',
			operation: 'create',
			channels: ['email', 'totp'],
			additionalFields: { ttlSeconds: 600 },
		});
		created.push(identity.identity_id as string);
		const email = identity.email as string;
		expect(email).toMatch(/@/);

		// 1. sign up at the demo app, 2. wait for the emailed code
		const since = new Date(Date.now() - 1000).toISOString();
		expect((await form('signup', { email })).status).toBeLessThan(500);
		const [msg] = await run({
			resource: 'message',
			operation: 'waitForCode',
			identityId: identity.identity_id,
			timeout: 60,
			options: { since, channel: 'email' },
		});
		expect(String(msg.code)).toMatch(/^\w{4,10}$/);

		// 3. verify the code; the demo then shows its 2FA setup (otpauth URI)
		const html = await (await form('verify', { email, code: String(msg.code) })).text();
		const uri = html.match(/id="otpauth-uri">([^<]+)</)?.[1]?.replace(/&amp;/g, '&');
		expect(uri).toMatch(/^otpauth:\/\//);

		// 4. enroll the authenticator and 5. confirm 2FA with its current code
		const [enrolled] = await run({
			resource: 'authenticator',
			operation: 'enroll',
			identityId: identity.identity_id,
			source: 'otpauthUri',
			otpauthUri: uri,
			additionalFields: {},
		});
		expect(String(enrolled.current_code)).toMatch(/^\d{6,8}$/);
		const done = await (await form('2fa', { email, code: String(enrolled.current_code) })).text();
		expect(done).toContain('two-factor authentication turned on');

		// 6. TOTP codes for the imported authenticator and the identity's own secret
		const [authCode] = await run({
			resource: 'totp',
			operation: 'getCode',
			identityId: identity.identity_id,
			options: { authenticatorId: enrolled.authenticator_id },
		});
		expect(String(authCode.code)).toMatch(/^\d{6,8}$/);
		const [ownCode] = await run({
			resource: 'totp',
			operation: 'getCode',
			identityId: identity.identity_id,
			options: {},
		});
		expect(String(ownCode.code)).toMatch(/^\d{6,8}$/);

		const list = await run({
			resource: 'identity',
			operation: 'getAll',
			returnAll: false,
			limit: 10,
			filters: {},
		});
		expect(list.map((i) => i.identity_id)).toContain(identity.identity_id);

		const [del] = await run({
			resource: 'identity',
			operation: 'delete',
			identityId: identity.identity_id,
		});
		expect(del.status).toBe('deleted');
		created.length = 0;
	}, 150_000);

	it('surfaces sandbox restrictions as NodeApiError with the Humanless code', async () => {
		const [identity] = await run({
			resource: 'identity',
			operation: 'create',
			channels: ['email'],
		});
		created.push(identity.identity_id as string);
		const err = await run({
			resource: 'authenticator',
			operation: 'enroll',
			identityId: identity.identity_id,
			source: 'secret',
			secret: 'JBSWY3DPEHPK3PXP',
			additionalFields: {},
		}).catch((e) => e as Error);
		expect((err as Error).message).toContain('sandbox_restricted');
	}, 60_000);
});
