import { describe, expect, it } from 'vitest';
import { NodeApiError, NodeOperationError } from 'n8n-workflow';
import { Humanless, parseBackupCodes } from '../nodes/Humanless/Humanless.node';
import { normalizeBaseUrl } from '../nodes/Humanless/transport';
import { HumanlessApi } from '../credentials/HumanlessApi.credentials';
import { createContext } from './mock.mjs';

const node = new Humanless();
const ID = '5b0d7c1e-8f2a-4c1b-9a63-2f1d0e7c4b11';

describe('description', () => {
	it('exposes the expected resources and operations, no SMS', () => {
		const d = node.description;
		expect(d.name).toBe('humanless');
		expect(d.usableAsTool).toBe(true);
		expect(d.credentials?.[0].name).toBe('humanlessApi');
		const ops = d.properties
			.filter((p) => p.name === 'operation')
			.flatMap((p) => (p.options as Array<{ value: string }>).map((o) => o.value));
		expect(ops).toEqual(
			expect.arrayContaining([
				'create',
				'delete',
				'get',
				'getAll',
				'waitForCode',
				'waitForLink',
				'waitForMessage',
				'getCode',
				'enroll',
			]),
		);
		expect(JSON.stringify(d.properties).toLowerCase()).not.toContain('"sms"');
	});

	it('credential sends a Bearer header and tests against /v1/identities', () => {
		const c = new HumanlessApi();
		expect(c.name).toBe('humanlessApi');
		expect(c.authenticate.properties.headers?.Authorization).toBe(
			'=Bearer {{$credentials.apiKey}}',
		);
		expect(c.test.request.url).toBe('/v1/identities?limit=1');
	});
});

describe('helpers', () => {
	it('normalizes base URLs like the SDK', () => {
		expect(normalizeBaseUrl('https://api.usehumanless.com/v1/')).toBe(
			'https://api.usehumanless.com',
		);
		expect(normalizeBaseUrl('')).toBe('https://api.usehumanless.com');
		expect(normalizeBaseUrl(undefined)).toBe('https://api.usehumanless.com');
	});
	it('parses pasted backup codes', () => {
		expect(parseBackupCodes('aaa-111, bbb-222\nccc-333  ddd-444')).toEqual([
			'aaa-111',
			'bbb-222',
			'ccc-333',
			'ddd-444',
		]);
		expect(parseBackupCodes('')).toEqual([]);
	});
});

describe('identity', () => {
	it('creates an identity with channels, ttl and domain', async () => {
		const { ctx, requests } = createContext({
			params: {
				resource: 'identity',
				operation: 'create',
				channels: ['email', 'totp'],
				additionalFields: { ttlSeconds: 900, domain: 'x.test' },
			},
			credentials: { apiKey: 'k', baseUrl: 'https://api.example.test/v1' },
			respond: () => ({ statusCode: 201, body: { identity_id: ID, email: 'a@x.test' } }),
		});
		const [out] = await node.execute.call(ctx);
		expect(out[0].json).toEqual({ identity_id: ID, email: 'a@x.test' });
		expect(out[0].pairedItem).toEqual({ item: 0 });
		expect(requests[0]).toMatchObject({
			method: 'POST',
			url: 'https://api.example.test/v1/identities',
			body: { channels: ['email', 'totp'], ttl_seconds: 900, domain: 'x.test' },
			returnFullResponse: true,
			ignoreHttpStatusErrors: true,
		});
	});

	it('sends declared platforms as a lower-case list', async () => {
		const { ctx, requests } = createContext({
			params: {
				resource: 'identity',
				operation: 'create',
				channels: ['email'],
				additionalFields: { declaredPlatforms: 'Google, apple' },
			},
			respond: () => ({ statusCode: 201, body: { identity_id: ID } }),
		});
		await node.execute.call(ctx);
		expect(requests[0].body).toEqual({
			channels: ['email'],
			declared_platforms: ['google', 'apple'],
		});
	});

	it('gets and deletes by id (URL-encoded)', async () => {
		const { ctx, requests } = createContext({
			params: [
				{ resource: 'identity', operation: 'get', identityId: 'a/b' },
				{ resource: 'identity', operation: 'delete', identityId: ID },
			],
			items: [{ json: {} }, { json: {} }],
			respond: (r) => ({
				statusCode: 200,
				body:
					r.method === 'DELETE' ? { identity_id: ID, status: 'deleted' } : { identity_id: 'a/b' },
			}),
		});
		const [out] = await node.execute.call(ctx);
		expect(requests[0].url).toBe('https://api.example.test/v1/identities/a%2Fb');
		expect(requests[1]).toMatchObject({
			method: 'DELETE',
			url: `https://api.example.test/v1/identities/${ID}`,
		});
		expect(out[1].json).toEqual({ identity_id: ID, status: 'deleted' });
	});

	it('lists with pagination when returnAll is on', async () => {
		let page = 0;
		const { ctx, requests } = createContext({
			params: {
				resource: 'identity',
				operation: 'getAll',
				returnAll: true,
				filters: { status: 'all' },
			},
			respond: () => {
				page++;
				return page === 1
					? {
							statusCode: 200,
							body: { identities: [{ identity_id: '1' }, { identity_id: '2' }], next_cursor: 'c2' },
						}
					: { statusCode: 200, body: { identities: [{ identity_id: '3' }], next_cursor: null } };
			},
		});
		const [out] = await node.execute.call(ctx);
		expect(out.map((o) => o.json.identity_id)).toEqual(['1', '2', '3']);
		expect(requests[0].qs).toEqual({ limit: 200, status: 'all' });
		expect(requests[1].qs).toEqual({ limit: 200, status: 'all', cursor: 'c2' });
	});

	it('respects limit', async () => {
		const { ctx, requests } = createContext({
			params: { resource: 'identity', operation: 'getAll', returnAll: false, limit: 2 },
			respond: () => ({
				statusCode: 200,
				body: { identities: [{ identity_id: '1' }, { identity_id: '2' }], next_cursor: 'more' },
			}),
		});
		const [out] = await node.execute.call(ctx);
		expect(out).toHaveLength(2);
		expect(requests).toHaveLength(1);
		expect(requests[0].qs).toEqual({ limit: 2 });
	});

	it('maps API errors to NodeApiError with the Humanless error code', async () => {
		const { ctx } = createContext({
			params: { resource: 'identity', operation: 'create', channels: ['email'] },
			respond: () => ({
				statusCode: 429,
				body: { error: { code: 'plan_limit', message: 'Too many active identities' } },
			}),
		});
		const err = await node.execute.call(ctx).catch((e) => e);
		expect(err).toBeInstanceOf(NodeApiError);
		expect(err.message).toContain('plan_limit');
		expect(err.httpCode).toBe('429');
	});

	it('continueOnFail returns the error as an item', async () => {
		const { ctx } = createContext({
			params: { resource: 'identity', operation: 'get', identityId: 'nope' },
			continueOnFail: true,
			respond: () => ({
				statusCode: 404,
				body: { error: { code: 'not_found', message: 'Identity not found' } },
			}),
		});
		const [out] = await node.execute.call(ctx);
		expect(out[0].json.error).toContain('not_found');
	});
});

describe('message wait', () => {
	it('waitForMessage (wait_for_verification_code) returns the next message, code or link', async () => {
		const replies = [
			{ statusCode: 408, body: { error: { code: 'timeout', message: 'no message' } } },
			{
				statusCode: 200,
				body: {
					type: 'magic_link',
					code: null,
					url: 'https://app.test/m',
					received_at: '2026-12-04T10:00:00.000Z',
				},
			},
		];
		const { ctx, requests } = createContext({
			params: {
				resource: 'message',
				operation: 'waitForMessage',
				identityId: ID,
				timeout: 30,
				options: {},
			},
			respond: () => replies.shift()!,
		});
		const [out] = await node.execute.call(ctx);
		expect(out[0].json).toMatchObject({ identity_id: ID, code: null, url: 'https://app.test/m' });
		expect(requests).toHaveLength(2);
	});

	it('re-polls on 408, skips messages without a code, returns the code', async () => {
		const replies = [
			{ statusCode: 408, body: { error: { code: 'timeout', message: 'no message' } } },
			{
				statusCode: 200,
				body: { type: 'raw', code: null, url: null, received_at: '2026-12-04T10:00:00.000Z' },
			},
			{
				statusCode: 200,
				body: { type: 'otp', code: '123456', url: null, received_at: '2026-12-04T10:00:01.000Z' },
			},
		];
		const { ctx, requests } = createContext({
			params: {
				resource: 'message',
				operation: 'waitForCode',
				identityId: ID,
				timeout: 30,
				options: {},
			},
			respond: () => replies.shift()!,
		});
		const [out] = await node.execute.call(ctx);
		expect(out[0].json).toMatchObject({ identity_id: ID, code: '123456' });
		expect(requests).toHaveLength(3);
		expect(requests[0].url).toBe(`https://api.example.test/v1/identities/${ID}/wait`);
		expect(requests[0].qs).toMatchObject({ channel: 'any' });
		expect(Number(requests[0].qs!.timeout)).toBeLessThanOrEqual(30);
		expect(requests[0].timeout).toBeGreaterThan(30_000);
	});

	it('with Received After, advances since past skipped messages', async () => {
		const since = '2026-12-04T10:00:00.000Z';
		const replies = [
			{
				statusCode: 200,
				body: { type: 'otp', code: '1', url: null, received_at: '2026-12-04T10:00:05.000Z' },
			},
			{
				statusCode: 200,
				body: {
					type: 'magic_link',
					code: null,
					url: 'https://app.test/m?t=x',
					received_at: '2026-12-04T10:00:06.000Z',
				},
			},
		];
		const { ctx, requests } = createContext({
			params: {
				resource: 'message',
				operation: 'waitForLink',
				identityId: ID,
				timeout: 30,
				options: { since, channel: 'email' },
			},
			respond: () => replies.shift()!,
		});
		const [out] = await node.execute.call(ctx);
		expect(out[0].json.url).toBe('https://app.test/m?t=x');
		expect(requests[0].qs).toMatchObject({ channel: 'email', since: Date.parse(since) });
		expect(requests[1].qs).toMatchObject({ since: Date.parse('2026-12-04T10:00:05.000Z') + 1 });
	});

	it('returns timed_out when errorOnTimeout is off', async () => {
		const { ctx } = createContext({
			params: {
				resource: 'message',
				operation: 'waitForCode',
				identityId: ID,
				timeout: 1,
				options: { errorOnTimeout: false },
			},
			respond: async () => {
				await new Promise((r) => setTimeout(r, 1100));
				return { statusCode: 408, body: {} };
			},
		});
		const [out] = await node.execute.call(ctx);
		expect(out[0].json).toEqual({ identity_id: ID, timed_out: true, code: null });
	});

	it('throws NodeOperationError on timeout by default', async () => {
		const { ctx } = createContext({
			params: {
				resource: 'message',
				operation: 'waitForLink',
				identityId: ID,
				timeout: 1,
				options: {},
			},
			respond: async () => {
				await new Promise((r) => setTimeout(r, 1100));
				return { statusCode: 408, body: {} };
			},
		});
		const err = await node.execute.call(ctx).catch((e) => e);
		expect(err).toBeInstanceOf(NodeOperationError);
		expect(err.message).toContain('No message with a link');
	});
});

describe('totp + authenticator', () => {
	it('gets a TOTP code for an imported authenticator', async () => {
		const { ctx, requests } = createContext({
			params: {
				resource: 'totp',
				operation: 'getCode',
				identityId: ID,
				options: { issuer: 'GitHub' },
			},
			respond: () => ({ statusCode: 200, body: { code: '654321', seconds_remaining: 12 } }),
		});
		const [out] = await node.execute.call(ctx);
		expect(out[0].json).toEqual({ identity_id: ID, code: '654321', seconds_remaining: 12 });
		expect(requests[0]).toMatchObject({
			url: `https://api.example.test/v1/identities/${ID}/totp`,
			qs: { issuer: 'GitHub' },
		});
	});

	it('enrolls from a setup key and stores backup codes', async () => {
		const { ctx, requests } = createContext({
			params: {
				resource: 'authenticator',
				operation: 'enroll',
				identityId: ID,
				source: 'secret',
				secret: 'JBSW Y3DP EHPK 3PXP',
				additionalFields: {
					issuer: 'Acme',
					digits: 6,
					algorithm: 'SHA1',
					period: 30,
					backupCodes: 'a1, b2\nc3',
				},
			},
			respond: (r) =>
				String(r.url).endsWith('/backup_codes')
					? { statusCode: 200, body: { authenticator_id: 'au_1', stored: 3, remaining: 3 } }
					: { statusCode: 201, body: { authenticator_id: 'au_1', current_code: '111222' } },
		});
		const [out] = await node.execute.call(ctx);
		expect(requests[0]).toMatchObject({
			method: 'POST',
			url: `https://api.example.test/v1/identities/${ID}/authenticators`,
			body: {
				secret: 'JBSWY3DPEHPK3PXP',
				issuer: 'Acme',
				digits: 6,
				algorithm: 'SHA1',
				period: 30,
			},
		});
		expect(requests[1]).toMatchObject({
			url: `https://api.example.test/v1/identities/${ID}/authenticators/au_1/backup_codes`,
			body: { codes: ['a1', 'b2', 'c3'] },
		});
		expect(out[0].json).toMatchObject({
			authenticator_id: 'au_1',
			current_code: '111222',
			backup_codes_stored: 3,
		});
	});

	it('enrolls from an otpauth URI without secret-only fields', async () => {
		const uri = 'otpauth://totp/Acme:me?secret=JBSWY3DPEHPK3PXP&issuer=Acme';
		const { ctx, requests } = createContext({
			params: {
				resource: 'authenticator',
				operation: 'enroll',
				identityId: ID,
				source: 'otpauthUri',
				otpauthUri: uri,
				additionalFields: { digits: 8 },
			},
			respond: () => ({ statusCode: 201, body: { authenticator_id: 'au_2' } }),
		});
		await node.execute.call(ctx);
		expect(requests[0].body).toEqual({ otpauth_uri: uri });
	});

	it('enrolls from a QR image binary as a data URL', async () => {
		const png = Buffer.from([0x89, 0x50, 0x4e, 0x47]);
		const { ctx, requests } = createContext({
			params: {
				resource: 'authenticator',
				operation: 'enroll',
				identityId: ID,
				source: 'qrImage',
				binaryPropertyName: 'data',
				additionalFields: {},
			},
			binary: { data: png, mimeType: 'image/png' },
			respond: () => ({ statusCode: 201, body: { authenticator_id: 'au_3' } }),
		});
		await node.execute.call(ctx);
		expect(requests[0].body).toEqual({
			qr_image: `data:image/png;base64,${png.toString('base64')}`,
		});
	});
});
