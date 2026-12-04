import type { INodeProperties } from 'n8n-workflow';

const identityIdField = (
	resource: string,
	operations: string[],
	description = 'The identity_id returned by Create Identity',
): INodeProperties => ({
	displayName: 'Identity ID',
	name: 'identityId',
	type: 'string',
	required: true,
	default: '',
	placeholder: '5b0d7c1e-8f2a-4c1b-9a63-2f1d0e7c4b11',
	description,
	displayOptions: { show: { resource: [resource], operation: operations } },
});

export const resourceProperty: INodeProperties = {
	displayName: 'Resource',
	name: 'resource',
	type: 'options',
	noDataExpression: true,
	options: [
		{ name: 'Authenticator', value: 'authenticator' },
		{ name: 'Identity', value: 'identity' },
		{ name: 'Message', value: 'message' },
		{ name: 'TOTP', value: 'totp' },
	],
	default: 'identity',
};

/* -------------------------------------------------------------------------- */
/*                                  Identity                                  */
/* -------------------------------------------------------------------------- */

export const identityOperations: INodeProperties = {
	displayName: 'Operation',
	name: 'operation',
	type: 'options',
	noDataExpression: true,
	displayOptions: { show: { resource: ['identity'] } },
	options: [
		{
			name: 'Create',
			value: 'create',
			description: 'Create a disposable identity (email inbox and/or TOTP secret)',
			action: 'Create an identity',
		},
		{
			name: 'Delete',
			value: 'delete',
			description: 'Delete an identity (idempotent)',
			action: 'Delete an identity',
		},
		{
			name: 'Get',
			value: 'get',
			description: 'Get an identity',
			action: 'Get an identity',
		},
		{
			name: 'Get Many',
			value: 'getAll',
			description: 'List identities this API key can use',
			action: 'Get many identities',
		},
	],
	default: 'create',
};

export const identityFields: INodeProperties[] = [
	{
		displayName: 'Channels',
		name: 'channels',
		type: 'multiOptions',
		options: [
			{ name: 'Email', value: 'email', description: 'A receive-only email inbox' },
			{ name: 'TOTP', value: 'totp', description: 'A TOTP secret for 2FA enrollment' },
		],
		default: ['email'],
		description: 'What the identity gets',
		displayOptions: { show: { resource: ['identity'], operation: ['create'] } },
	},
	{
		displayName: 'Additional Fields',
		name: 'additionalFields',
		type: 'collection',
		placeholder: 'Add Field',
		default: {},
		displayOptions: { show: { resource: ['identity'], operation: ['create'] } },
		options: [
			{
				displayName: 'Domain',
				name: 'domain',
				type: 'string',
				default: '',
				description: 'Email domain to use (a platform domain or one of your verified domains)',
			},
			{
				displayName: 'TTL (Seconds)',
				name: 'ttlSeconds',
				type: 'number',
				typeOptions: { minValue: 1 },
				default: 3600,
				description:
					'Lifetime of the identity in seconds. Defaults to the server default (1 hour).',
			},
		],
	},
	identityIdField('identity', ['delete', 'get']),
	{
		displayName: 'Return All',
		name: 'returnAll',
		type: 'boolean',
		default: false,
		description: 'Whether to return all results or only up to a given limit',
		displayOptions: { show: { resource: ['identity'], operation: ['getAll'] } },
	},
	{
		displayName: 'Limit',
		name: 'limit',
		type: 'number',
		typeOptions: { minValue: 1, maxValue: 200 },
		default: 50,
		description: 'Max number of results to return',
		displayOptions: { show: { resource: ['identity'], operation: ['getAll'], returnAll: [false] } },
	},
	{
		displayName: 'Filters',
		name: 'filters',
		type: 'collection',
		placeholder: 'Add Filter',
		default: {},
		displayOptions: { show: { resource: ['identity'], operation: ['getAll'] } },
		options: [
			{
				displayName: 'Status',
				name: 'status',
				type: 'options',
				options: [
					{ name: 'Active', value: 'active' },
					{ name: 'All', value: 'all', description: 'Also deleted and expired identities' },
				],
				default: 'active',
			},
		],
	},
];

/* -------------------------------------------------------------------------- */
/*                                   Message                                  */
/* -------------------------------------------------------------------------- */

export const messageOperations: INodeProperties = {
	displayName: 'Operation',
	name: 'operation',
	type: 'options',
	noDataExpression: true,
	displayOptions: { show: { resource: ['message'] } },
	options: [
		{
			name: 'Wait for Code',
			value: 'waitForCode',
			description: 'Wait for a message containing an OTP code and return the parsed code',
			action: 'Wait for a verification code',
		},
		{
			name: 'Wait for Link',
			value: 'waitForLink',
			description: 'Wait for a message containing a magic link and return the parsed URL',
			action: 'Wait for a magic link',
		},
	],
	default: 'waitForCode',
};

export const messageFields: INodeProperties[] = [
	identityIdField('message', ['waitForCode', 'waitForLink']),
	{
		displayName: 'Timeout (Seconds)',
		name: 'timeout',
		type: 'number',
		typeOptions: { minValue: 1, maxValue: 900 },
		default: 60,
		description: 'How long to wait in total before giving up',
		displayOptions: { show: { resource: ['message'] } },
	},
	{
		displayName: 'Options',
		name: 'options',
		type: 'collection',
		placeholder: 'Add Option',
		default: {},
		displayOptions: { show: { resource: ['message'] } },
		options: [
			{
				displayName: 'Channel',
				name: 'channel',
				type: 'options',
				options: [
					{ name: 'Any', value: 'any' },
					{ name: 'Email', value: 'email' },
				],
				default: 'any',
				description: 'Which inbox to watch',
			},
			{
				displayName: 'Error on Timeout',
				name: 'errorOnTimeout',
				type: 'boolean',
				default: true,
				description:
					'Whether to fail when nothing arrives in time. If off, the node outputs {"timed_out": true} instead.',
			},
			{
				displayName: 'Received After',
				name: 'since',
				type: 'dateTime',
				default: '',
				description:
					'Only consider messages received at or after this time (consumed or not). Set it to a time taken just before you triggered the send to make the wait race-free and repeatable. If empty, the oldest unconsumed message is returned and consumed.',
			},
		],
	},
];

/* -------------------------------------------------------------------------- */
/*                                    TOTP                                    */
/* -------------------------------------------------------------------------- */

export const totpOperations: INodeProperties = {
	displayName: 'Operation',
	name: 'operation',
	type: 'options',
	noDataExpression: true,
	displayOptions: { show: { resource: ['totp'] } },
	options: [
		{
			name: 'Get Code',
			value: 'getCode',
			description:
				"Get the current TOTP code for the identity's secret or one of its imported authenticators",
			action: 'Get a TOTP code',
		},
	],
	default: 'getCode',
};

export const totpFields: INodeProperties[] = [
	identityIdField('totp', ['getCode']),
	{
		displayName: 'Options',
		name: 'options',
		type: 'collection',
		placeholder: 'Add Option',
		default: {},
		displayOptions: { show: { resource: ['totp'], operation: ['getCode'] } },
		options: [
			{
				displayName: 'Authenticator ID',
				name: 'authenticatorId',
				type: 'string',
				default: '',
				description: 'Use this imported authenticator instead of the identity TOTP secret',
			},
			{
				displayName: 'Issuer',
				name: 'issuer',
				type: 'string',
				default: '',
				description: 'Pick the imported authenticator with this issuer (e.g. "GitHub")',
			},
		],
	},
];

/* -------------------------------------------------------------------------- */
/*                                Authenticator                               */
/* -------------------------------------------------------------------------- */

export const authenticatorOperations: INodeProperties = {
	displayName: 'Operation',
	name: 'operation',
	type: 'options',
	noDataExpression: true,
	displayOptions: { show: { resource: ['authenticator'] } },
	options: [
		{
			name: 'Enroll',
			value: 'enroll',
			description:
				'Import a TOTP authenticator (2FA) from an otpauth:// URI, a setup key or a QR code image',
			action: 'Enroll an authenticator',
		},
	],
	default: 'enroll',
};

export const authenticatorFields: INodeProperties[] = [
	identityIdField('authenticator', ['enroll']),
	{
		displayName: 'Source',
		name: 'source',
		type: 'options',
		options: [
			{
				name: 'otpauth:// URI',
				value: 'otpauthUri',
				description: 'The URI encoded in the QR code',
			},
			{
				name: 'QR Code Image',
				value: 'qrImage',
				description: 'A PNG/JPEG of the QR code (max 2 MB) from a binary property',
			},
			{
				name: 'Setup Key',
				value: 'secret',
				description: 'The base32 secret shown under "can\'t scan the code?"',
			},
		],
		default: 'otpauthUri',
		displayOptions: { show: { resource: ['authenticator'], operation: ['enroll'] } },
	},
	{
		displayName: 'otpauth:// URI',
		name: 'otpauthUri',
		type: 'string',
		typeOptions: { password: true },
		required: true,
		default: '',
		placeholder: 'otpauth://totp/Issuer:account?secret=...&issuer=Issuer',
		displayOptions: {
			show: { resource: ['authenticator'], operation: ['enroll'], source: ['otpauthUri'] },
		},
	},
	{
		displayName: 'Setup Key',
		name: 'secret',
		type: 'string',
		typeOptions: { password: true },
		required: true,
		default: '',
		description: 'Base32 TOTP secret',
		displayOptions: {
			show: { resource: ['authenticator'], operation: ['enroll'], source: ['secret'] },
		},
	},
	{
		displayName: 'Input Binary Field',
		name: 'binaryPropertyName',
		type: 'string',
		required: true,
		default: 'data',
		hint: 'The name of the input binary field containing the QR code image',
		displayOptions: {
			show: { resource: ['authenticator'], operation: ['enroll'], source: ['qrImage'] },
		},
	},
	{
		displayName: 'Additional Fields',
		name: 'additionalFields',
		type: 'collection',
		placeholder: 'Add Field',
		default: {},
		displayOptions: { show: { resource: ['authenticator'], operation: ['enroll'] } },
		options: [
			{
				displayName: 'Algorithm',
				name: 'algorithm',
				type: 'options',
				options: [
					{ name: 'SHA1', value: 'SHA1' },
					{ name: 'SHA256', value: 'SHA256' },
					{ name: 'SHA512', value: 'SHA512' },
				],
				default: 'SHA1',
				description: 'Only used with a setup key (a URI or QR code carries its own)',
			},
			{
				displayName: 'Backup Codes',
				name: 'backupCodes',
				type: 'string',
				typeOptions: { password: true },
				default: '',
				description:
					'Recovery codes the site showed when 2FA was enabled, separated by commas, spaces or new lines. They are stored with the authenticator.',
			},
			{
				displayName: 'Digits',
				name: 'digits',
				type: 'options',
				options: [
					{ name: '6', value: 6 },
					{ name: '8', value: 8 },
				],
				default: 6,
				description: 'Only used with a setup key',
			},
			{
				displayName: 'Issuer',
				name: 'issuer',
				type: 'string',
				default: '',
				description: 'Name of the app the authenticator is for, e.g. "GitHub"',
			},
			{
				displayName: 'Label',
				name: 'label',
				type: 'string',
				default: '',
				description: 'Account label, e.g. the login email',
			},
			{
				displayName: 'Period (Seconds)',
				name: 'period',
				type: 'number',
				typeOptions: { minValue: 1 },
				default: 30,
				description: 'Only used with a setup key',
			},
		],
	},
];
