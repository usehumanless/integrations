# Humanless for Python agent frameworks

**Identity for AI agents.** [Humanless](https://usehumanless.com/?utm_source=gh-integrations-python&utm_medium=readme) gives agents email inboxes with parsed OTP codes and magic links, TOTP, authenticator import (QR / otpauth / setup key), backup codes, scoped per-agent keys and an audit log. This workspace holds four PyPI packages that wrap the [`humanless`](https://pypi.org/project/humanless/) Python SDK:

| Package | Import | Framework hook |
|---|---|---|
| `humanless-agent-tools` | `humanless_agent_tools` | Shared core: tool names, descriptions, pydantic schemas, handlers, in-memory fake API (`humanless_agent_tools.testing`) |
| `langchain-humanless` | `langchain_humanless` | `HumanlessToolkit(BaseToolkit)` + one `BaseTool` per operation |
| `llama-index-tools-humanless` | `llama_index.tools.humanless` | `HumanlessToolSpec(BaseToolSpec)` |
| `crewai-humanless` | `crewai_humanless` | One `crewai.tools.BaseTool` per operation + `humanless_tools()` |

Separate packages follow each ecosystem's discovery convention (`langchain-<name>` partner packages, `llama-index-tools-<name>` on LlamaHub). Tool names and descriptions match the Humanless remote MCP server, so agents see the same tools everywhere. SMS is not exposed (coming soon).

## Development

```bash
uv sync -p 3.12                      # Python 3.11-3.13 (CrewAI does not support 3.14 yet)
uv run pytest -c pyproject.toml packages              # mocked tests, no network
HUMANLESS_LIVE=1 uv run pytest -c pyproject.toml packages -k live   # live, free sandbox key + demo app
```

Live tests mint a free 1-hour sandbox key (or use `HUMANLESS_SANDBOX_KEY`), run the demo app's sign-up, email code and 2FA flow at https://api.usehumanless.com/demo/acme, and delete the identity they create.

## Use policy

Use Humanless only for apps and accounts you own or are authorized to use or test. Never create bulk or fake accounts, and never use it to bypass someone else's verification.
