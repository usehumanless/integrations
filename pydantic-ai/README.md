# Humanless sign-in checks for Pydantic AI

Before a scheduled invoice export, let an Pydantic AI agent check whether the authorized portal has a saved browser session or login. The tool returns two flags and a status. It does not request a password, cookie or verification code. The operator fixes the identity and site before constructing the agent.

## Run the check

From this directory, use Python 3.12 and install the versions used for the offline checks.

```sh
python -m pip install agno==3.3.5 humanless==0.3.2
python -m unittest test_sign_in
```

For a live check, supply a read-only `HUMANLESS_API_KEY` from your secret store, the assigned `HUMANLESS_IDENTITY_ID` and the authorized `PORTAL_ORIGIN` (for example `https://portal.example.org`). Run `python sign_in.py`. Use a scoped key when available. No model key is required for this check.

Import `build_agent()` from `sign_in.py` for the Pydantic AI agent. Configure the model in your application. A browser worker still needs to verify the account and workspace on the portal. Stop on an unexpected account, a missing sign-in option or an unavailable result. The check does not open the site or establish that a stored session is still valid.

[Humanless session metadata](https://usehumanless.com/docs/saved-logins?utm_source=agno&utm_medium=example) · [Pydantic AI function tools](https://docs.agno.com/tools/creating-tools/python-functions)
