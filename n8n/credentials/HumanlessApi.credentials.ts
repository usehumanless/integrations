import type {
	IAuthenticateGeneric,
	Icon,
	ICredentialTestRequest,
	ICredentialType,
	INodeProperties,
} from 'n8n-workflow';

export class HumanlessApi implements ICredentialType {
	name = 'humanlessApi';

	displayName = 'Humanless API';

	icon: Icon = { light: 'file:../icons/humanless.svg', dark: 'file:../icons/humanless.dark.svg' };

	documentationUrl = 'https://usehumanless.com/docs';

	properties: INodeProperties[] = [
		{
			displayName: 'API Key',
			name: 'apiKey',
			type: 'string',
			typeOptions: { password: true },
			default: '',
			required: true,
			placeholder: 'hl_live_...',
			description:
				'A Humanless API key (account key or per-agent scoped key). Create one in the Humanless dashboard, or mint a free 1-hour sandbox key with POST https://api.usehumanless.com/v1/sandbox/keys.',
		},
		{
			displayName: 'Base URL',
			name: 'baseUrl',
			type: 'string',
			default: 'https://api.usehumanless.com',
			description:
				'The Humanless API origin, without /v1. Leave the default unless told otherwise.',
		},
	];

	authenticate: IAuthenticateGeneric = {
		type: 'generic',
		properties: {
			headers: {
				Authorization: '=Bearer {{$credentials.apiKey}}',
			},
		},
	};

	test: ICredentialTestRequest = {
		request: {
			baseURL: '={{$credentials.baseUrl.replace(/\\/+$/, "").replace(/\\/v1$/i, "")}}',
			url: '/v1/identities?limit=1',
			method: 'GET',
		},
	};
}
