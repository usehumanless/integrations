import type {
	IDataObject,
	IExecuteFunctions,
	INodeExecutionData,
	INodeType,
	INodeTypeDescription,
	JsonObject,
} from 'n8n-workflow';
import { NodeApiError, NodeConnectionTypes, NodeOperationError } from 'n8n-workflow';

import {
	authenticatorFields,
	authenticatorOperations,
	identityFields,
	identityOperations,
	messageFields,
	messageOperations,
	resourceProperty,
	totpFields,
	totpOperations,
} from './descriptions';
import { humanlessRequest, waitForMessage } from './transport';

const identityPath = (identityId: string) => `/v1/identities/${encodeURIComponent(identityId)}`;

/** Splits pasted backup codes on commas, whitespace and new lines. */
export function parseBackupCodes(input: string): string[] {
	return input
		.split(/[\s,;]+/)
		.map((c) => c.trim())
		.filter(Boolean);
}

export class Humanless implements INodeType {
	description: INodeTypeDescription = {
		displayName: 'Humanless',
		name: 'humanless',
		icon: { light: 'file:../../icons/humanless.svg', dark: 'file:../../icons/humanless.dark.svg' },
		group: ['transform'],
		version: 1,
		subtitle: '={{$parameter["operation"] + ": " + $parameter["resource"]}}',
		description:
			'Identity for AI agents: email inboxes with parsed OTP codes and magic links, TOTP and authenticator import',
		defaults: {
			name: 'Humanless',
		},
		usableAsTool: true,
		inputs: [NodeConnectionTypes.Main],
		outputs: [NodeConnectionTypes.Main],
		credentials: [
			{
				name: 'humanlessApi',
				required: true,
			},
		],
		properties: [
			{
				displayName:
					'Use Humanless only for apps and accounts you own or are authorized to use or test. Never create bulk or fake accounts or bypass verification of services you do not control.',
				name: 'usePolicyNotice',
				type: 'notice',
				default: '',
			},
			resourceProperty,
			identityOperations,
			messageOperations,
			totpOperations,
			authenticatorOperations,
			...identityFields,
			...messageFields,
			...totpFields,
			...authenticatorFields,
		],
	};

	async execute(this: IExecuteFunctions): Promise<INodeExecutionData[][]> {
		const items = this.getInputData();
		const returnData: INodeExecutionData[] = [];

		for (let i = 0; i < items.length; i++) {
			try {
				const resource = this.getNodeParameter('resource', i) as string;
				const operation = this.getNodeParameter('operation', i) as string;
				const results = await runOperation.call(this, resource, operation, i);
				for (const json of results) returnData.push({ json, pairedItem: { item: i } });
			} catch (error) {
				if (this.continueOnFail()) {
					returnData.push({
						json: { error: (error as Error).message },
						pairedItem: { item: i },
					});
					continue;
				}
				if (error instanceof NodeApiError) {
					// returns the original error (already carries itemIndex, httpCode and description)
					throw new NodeApiError(this.getNode(), error as unknown as JsonObject, { itemIndex: i });
				}
				throw new NodeOperationError(this.getNode(), error as Error, { itemIndex: i });
			}
		}

		return [returnData];
	}
}

async function runOperation(
	this: IExecuteFunctions,
	resource: string,
	operation: string,
	i: number,
): Promise<IDataObject[]> {
	if (resource === 'identity') {
		if (operation === 'create') {
			const channels = this.getNodeParameter('channels', i, ['email']) as string[];
			const additional = this.getNodeParameter('additionalFields', i, {}) as IDataObject;
			const body: IDataObject = { channels: channels.length ? channels : ['email'] };
			if (additional.domain) body.domain = additional.domain;
			if (additional.ttlSeconds) body.ttl_seconds = additional.ttlSeconds;
			const declared = String(additional.declaredPlatforms ?? '')
				.split(/[\s,]+/)
				.map((p) => p.trim().toLowerCase())
				.filter(Boolean);
			if (declared.length) body.declared_platforms = declared;
			const res = await humanlessRequest.call(this, i, 'POST', '/v1/identities', { body });
			return [res.body];
		}
		if (operation === 'get') {
			const identityId = this.getNodeParameter('identityId', i) as string;
			return [(await humanlessRequest.call(this, i, 'GET', identityPath(identityId))).body];
		}
		if (operation === 'delete') {
			const identityId = this.getNodeParameter('identityId', i) as string;
			const res = await humanlessRequest.call(this, i, 'DELETE', identityPath(identityId));
			return [{ identity_id: identityId, status: 'deleted', ...res.body }];
		}
		if (operation === 'getAll') {
			const returnAll = this.getNodeParameter('returnAll', i, false) as boolean;
			const limit = returnAll ? Infinity : (this.getNodeParameter('limit', i, 50) as number);
			const filters = this.getNodeParameter('filters', i, {}) as IDataObject;
			const out: IDataObject[] = [];
			let cursor: string | null = null;
			do {
				const qs: IDataObject = { limit: Math.min(200, limit - out.length) };
				if (filters.status) qs.status = filters.status;
				if (cursor) qs.cursor = cursor;
				const res = await humanlessRequest.call(this, i, 'GET', '/v1/identities', { qs });
				const page = res.body as { identities?: IDataObject[]; next_cursor?: string | null };
				out.push(...(page.identities ?? []));
				cursor = page.next_cursor ?? null;
			} while (cursor && out.length < limit);
			return out.slice(0, limit === Infinity ? undefined : limit);
		}
	}

	if (
		resource === 'message' &&
		(operation === 'waitForCode' || operation === 'waitForLink' || operation === 'waitForMessage')
	) {
		const identityId = this.getNodeParameter('identityId', i) as string;
		const timeout = this.getNodeParameter('timeout', i, 60) as number;
		const options = this.getNodeParameter('options', i, {}) as IDataObject;
		let since: number | undefined;
		if (options.since) {
			since = new Date(options.since as string).getTime();
			if (Number.isNaN(since)) {
				throw new NodeOperationError(this.getNode(), 'Received After is not a valid date', {
					itemIndex: i,
				});
			}
		}
		// waitForMessage (= MCP wait_for_verification_code) takes the next message, with a code and/or a link
		const field = operation === 'waitForCode' ? 'code' : operation === 'waitForLink' ? 'url' : null;
		const message = await waitForMessage.call(this, i, {
			identityId,
			channel: (options.channel as string) || 'any',
			timeoutSeconds: timeout,
			since,
			accept: (m) => field === null || (m[field] !== null && m[field] !== undefined),
		});
		if (message) return [{ identity_id: identityId, ...message }];
		if (options.errorOnTimeout === false) {
			return [
				field === null
					? { identity_id: identityId, timed_out: true, code: null, url: null }
					: { identity_id: identityId, timed_out: true, [field]: null },
			];
		}
		const what =
			field === 'code'
				? 'message with a code'
				: field === 'url'
					? 'message with a link'
					: 'message';
		throw new NodeOperationError(this.getNode(), `No ${what} arrived within ${timeout}s`, {
			itemIndex: i,
			description: 'Increase the timeout, or check that the app sent to this identity.',
		});
	}

	if (resource === 'totp' && operation === 'getCode') {
		const identityId = this.getNodeParameter('identityId', i) as string;
		const options = this.getNodeParameter('options', i, {}) as IDataObject;
		const qs: IDataObject = {};
		if (options.authenticatorId) qs.authenticator_id = options.authenticatorId;
		if (options.issuer) qs.issuer = options.issuer;
		const res = await humanlessRequest.call(this, i, 'GET', `${identityPath(identityId)}/totp`, {
			qs,
		});
		return [{ identity_id: identityId, ...res.body }];
	}

	if (resource === 'authenticator' && operation === 'enroll') {
		const identityId = this.getNodeParameter('identityId', i) as string;
		const source = this.getNodeParameter('source', i) as string;
		const additional = this.getNodeParameter('additionalFields', i, {}) as IDataObject;
		const body: IDataObject = {};
		if (source === 'otpauthUri') {
			body.otpauth_uri = this.getNodeParameter('otpauthUri', i) as string;
		} else if (source === 'secret') {
			body.secret = (this.getNodeParameter('secret', i) as string).replace(/\s+/g, '');
			if (additional.algorithm) body.algorithm = additional.algorithm;
			if (additional.digits) body.digits = Number(additional.digits);
			if (additional.period) body.period = additional.period;
		} else if (source === 'qrImage') {
			const binaryPropertyName = this.getNodeParameter('binaryPropertyName', i) as string;
			const binary = this.helpers.assertBinaryData(i, binaryPropertyName);
			const buffer = await this.helpers.getBinaryDataBuffer(i, binaryPropertyName);
			body.qr_image = `data:${binary.mimeType || 'image/png'};base64,${buffer.toString('base64')}`;
		} else {
			throw new NodeOperationError(this.getNode(), `Unknown source: ${source}`, { itemIndex: i });
		}
		if (additional.issuer) body.issuer = additional.issuer;
		if (additional.label) body.label = additional.label;

		const path = `${identityPath(identityId)}/authenticators`;
		const res = await humanlessRequest.call(this, i, 'POST', path, { body });
		const result: IDataObject = { ...res.body };

		const codes = parseBackupCodes((additional.backupCodes as string | undefined) ?? '');
		if (codes.length) {
			const authenticatorId = res.body.authenticator_id as string;
			const stored = await humanlessRequest.call(
				this,
				i,
				'POST',
				`${path}/${encodeURIComponent(authenticatorId)}/backup_codes`,
				{ body: { codes } },
			);
			result.backup_codes_stored = stored.body.stored;
			result.backup_codes_remaining = stored.body.remaining;
		}
		return [result];
	}

	throw new NodeOperationError(
		this.getNode(),
		`Unsupported operation "${operation}" for resource "${resource}"`,
		{ itemIndex: i },
	);
}
