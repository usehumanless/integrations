"""Run a Skyvern task that signs up on the Acme demo app, getting the emailed code through the bridge.

    # 1. run the bridge somewhere Skyvern can reach (Skyvern Cloud cannot call localhost: use a tunnel or a host)
    HUMANLESS_API_KEY=... SKYVERN_API_KEY=... uv run humanless-skyvern-bridge
    # 2. run this (needs the Skyvern SDK: uv run --with skyvern==1.0.58 python examples/run_skyvern_task.py)
    BRIDGE_URL=https://your-bridge.example.com HUMANLESS_API_KEY=... SKYVERN_API_KEY=... python examples/run_skyvern_task.py

The demo app only mails sandbox inboxes: use a sandbox key (POST https://api.usehumanless.com/v1/sandbox/keys) as
HUMANLESS_API_KEY for both the bridge and this script. Use Humanless only for apps and accounts you own or are
authorized to use or test.
"""

import asyncio
import os

from humanless import Humanless
from skyvern import Skyvern

DEMO_URL = "https://api.usehumanless.com/demo/acme"


async def main() -> None:
    bridge = os.environ["BRIDGE_URL"].rstrip("/")
    with Humanless() as hl:  # HUMANLESS_API_KEY
        inbox = hl.create_identity(["email"], ttl_seconds=3600)
        try:
            skyvern = Skyvern(api_key=os.environ["SKYVERN_API_KEY"])
            run = await skyvern.run_task(
                prompt=(
                    f"Create an Acme account with the email {inbox['email']}. When the site asks for the "
                    "verification code sent by email, enter it and verify the email. COMPLETE when the page says "
                    "'Turn on two-factor authentication' or 'Email verified'."
                ),
                url=DEMO_URL,
                # Skyvern POSTs here whenever it needs the code; the bridge waits for it in the Humanless inbox
                totp_url=f"{bridge}/skyvern/totp/email/{inbox['identity_id']}",
                wait_for_completion=True,
                timeout=900,
            )
            print(run.status, run.output)
        finally:
            hl.delete_identity(inbox["identity_id"])


if __name__ == "__main__":
    asyncio.run(main())
