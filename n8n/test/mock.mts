import type {
	IDataObject,
	IExecuteFunctions,
	IHttpRequestOptions,
	INodeExecutionData,
} from 'n8n-workflow';

export interface MockResponse {
	statusCode: number;
	body: unknown;
	headers?: IDataObject;
}

export type Responder = (req: IHttpRequestOptions) => MockResponse | Promise<MockResponse>;

export interface MockContext {
	ctx: IExecuteFunctions;
	requests: IHttpRequestOptions[];
}

/**
 * A minimal IExecuteFunctions for unit tests. `params` holds node parameters (one object per item,
 * or a single object for all items). Every HTTP request goes to `respond` and is recorded.
 */
export function createContext(opts: {
	params: IDataObject | IDataObject[];
	respond: Responder;
	items?: INodeExecutionData[];
	credentials?: IDataObject;
	continueOnFail?: boolean;
	binary?: { data: Buffer; mimeType: string };
}): MockContext {
	const requests: IHttpRequestOptions[] = [];
	const items = opts.items ?? [{ json: {} }];
	const paramsFor = (i: number) => (Array.isArray(opts.params) ? opts.params[i] : opts.params);
	const node = {
		id: 'n1',
		name: 'Humanless',
		type: 'n8n-nodes-humanless.humanless',
		typeVersion: 1,
		position: [0, 0],
		parameters: {},
	};

	const ctx = {
		getInputData: () => items,
		getNode: () => node,
		continueOnFail: () => opts.continueOnFail ?? false,
		getNodeParameter: (name: string, i: number, fallback?: unknown) => {
			const p = paramsFor(i);
			return name in p ? p[name] : fallback;
		},
		getCredentials: async () =>
			opts.credentials ?? { apiKey: 'hl_test', baseUrl: 'https://api.example.test' },
		helpers: {
			httpRequestWithAuthentication: async function (_cred: string, req: IHttpRequestOptions) {
				requests.push(req);
				return await opts.respond(req);
			},
			assertBinaryData: () => {
				if (!opts.binary) throw new Error('no binary');
				return { mimeType: opts.binary.mimeType, data: '' };
			},
			getBinaryDataBuffer: async () => {
				if (!opts.binary) throw new Error('no binary');
				return opts.binary.data;
			},
		},
	} as unknown as IExecuteFunctions;

	return { ctx, requests };
}
