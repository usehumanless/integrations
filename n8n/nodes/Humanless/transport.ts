import type {
	IDataObject,
	IExecuteFunctions,
	IHttpRequestMethods,
	IHttpRequestOptions,
	JsonObject,
} from 'n8n-workflow';
import { NodeApiError } from 'n8n-workflow';

export const DEFAULT_BASE_URL = 'https://api.usehumanless.com';

/** Server-side cap on a single long-poll round of GET /v1/identities/:id/wait. */
export const MAX_ROUND_SECONDS = 60;

/** Origin without trailing slashes or a trailing /v1 (paths add /v1/... themselves). */
export function normalizeBaseUrl(url: string | undefined): string {
	const u = (url || DEFAULT_BASE_URL).trim();
	return u.replace(/\/+$/, '').replace(/\/v1$/i, '').replace(/\/+$/, '');
}

export interface HumanlessResponse {
	statusCode: number;
	body: IDataObject;
}

interface ErrorBody {
	error?: { code?: string; message?: string; details?: IDataObject };
}

/**
 * Calls the Humanless REST API with the node's `humanlessApi` credential.
 * Throws NodeApiError for non-2xx responses, except the status codes listed in `allowStatus`,
 * which are returned to the caller (e.g. 408 from the long-poll wait endpoint).
 */
export async function humanlessRequest(
	this: IExecuteFunctions,
	itemIndex: number,
	method: IHttpRequestMethods,
	path: string,
	options: {
		qs?: IDataObject;
		body?: IDataObject;
		timeoutMs?: number;
		allowStatus?: number[];
	} = {},
): Promise<HumanlessResponse> {
	const credentials = await this.getCredentials('humanlessApi', itemIndex);
	const baseUrl = normalizeBaseUrl(credentials.baseUrl as string | undefined);

	const request: IHttpRequestOptions = {
		method,
		url: `${baseUrl}${path}`,
		headers: { Accept: 'application/json' },
		json: true,
		returnFullResponse: true,
		ignoreHttpStatusErrors: true,
	};
	if (options.qs && Object.keys(options.qs).length) request.qs = options.qs;
	if (options.body !== undefined) request.body = options.body;
	if (options.timeoutMs !== undefined) request.timeout = options.timeoutMs;

	const response = (await this.helpers.httpRequestWithAuthentication.call(
		this,
		'humanlessApi',
		request,
	)) as { statusCode: number; body: unknown; headers?: IDataObject };

	const statusCode = Number(response.statusCode);
	let body = response.body as unknown;
	if (typeof body === 'string' && body.length) {
		try {
			body = JSON.parse(body);
		} catch {
			// keep the raw text
		}
	}

	if ((statusCode >= 200 && statusCode < 300) || options.allowStatus?.includes(statusCode)) {
		return { statusCode, body: (body ?? {}) as IDataObject };
	}

	const err = (body as ErrorBody | null)?.error;
	const code = err?.code ?? `http_${statusCode}`;
	const message =
		err?.message ?? (typeof body === 'string' ? body.slice(0, 200) : 'Request failed');
	const retryAfter = response.headers?.['retry-after'];
	const descriptionParts = [`Humanless error code: ${code}`];
	if (retryAfter) descriptionParts.push(`Retry after ${String(retryAfter)}s`);
	if (err?.details) descriptionParts.push(`Details: ${JSON.stringify(err.details)}`);
	descriptionParts.push(`See https://usehumanless.com/docs/errors#${code}`);

	throw new NodeApiError(
		this.getNode(),
		{ code, message, status: statusCode, details: err?.details ?? null } as JsonObject,
		{
			message: `${code}: ${message}`,
			description: descriptionParts.join('. '),
			httpCode: String(statusCode),
			itemIndex,
		},
	);
}

export interface WaitParams {
	identityId: string;
	channel: string;
	timeoutSeconds: number;
	/** Unix ms; only messages received at or after it are eligible. */
	since?: number;
	accept: (message: IDataObject) => boolean;
}

/**
 * Long-polls GET /v1/identities/:id/wait until a message accepted by `accept` arrives or the overall
 * deadline passes (returns null then). Mirrors the official SDK's waitForCode / waitForLink:
 * 408 means "round timed out, poll again"; with `since`, rejected messages are skipped by
 * advancing `since` past their received_at.
 */
export async function waitForMessage(
	this: IExecuteFunctions,
	itemIndex: number,
	params: WaitParams,
	now: () => number = Date.now,
): Promise<IDataObject | null> {
	const deadline = now() + params.timeoutSeconds * 1000;
	let seenUntil: string | null = null;
	const path = `/v1/identities/${encodeURIComponent(params.identityId)}/wait`;

	for (;;) {
		const remaining = (deadline - now()) / 1000;
		if (remaining <= 0) return null;
		const round = Math.min(MAX_ROUND_SECONDS, Math.max(0, Math.round(remaining * 10) / 10));
		const qs: IDataObject = { channel: params.channel, timeout: round };
		if (params.since !== undefined) {
			const s = seenUntil ? Math.max(params.since, Date.parse(seenUntil) + 1) : params.since;
			qs.since = Math.floor(s);
		}
		const res = await humanlessRequest.call(this, itemIndex, 'GET', path, {
			qs,
			// keep the HTTP connection open a little longer than the server-side round
			timeoutMs: (round + 15) * 1000,
			allowStatus: [408],
		});
		if (res.statusCode === 408) continue;
		if (params.accept(res.body)) return res.body;
		seenUntil = (res.body.received_at as string | undefined) ?? seenUntil;
	}
}
