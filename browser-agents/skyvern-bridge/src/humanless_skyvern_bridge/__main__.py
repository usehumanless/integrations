"""humanless-skyvern-bridge: run the bridge with uvicorn (HOST/PORT env, default 0.0.0.0:8787)."""

import argparse
import logging
import os
import sys
from typing import Optional, Sequence

from . import __version__

DESCRIPTION = "Skyvern totp_url bridge backed by Humanless: serves authenticator, email and SMS codes to Skyvern tasks."

EPILOG = """environment:
  HUMANLESS_API_KEY            required: Humanless key (identity-scoped, read + totp)
  SKYVERN_API_KEY              required: verifies Skyvern's signature
  BRIDGE_ALLOW_UNSIGNED=1      skip signature check (local tests only)
  BRIDGE_ALLOWED_IDENTITY_IDS  optional comma-separated identity allowlist
  BRIDGE_WAIT_SECONDS          long-poll per request (default 20, max 25)
  HUMANLESS_BASE_URL           optional API base URL
  HOST / PORT                  default 0.0.0.0 / 8787
  LOG_LEVEL                    default INFO

docs: https://usehumanless.com/docs?utm_source=humanless-skyvern-bridge&utm_medium=cli"""


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="humanless-skyvern-bridge",
        description=DESCRIPTION,
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", "-V", action="version", version=f"%(prog)s {__version__}")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> None:
    # --help/--version exit here, before any key is required.
    parse_args(sys.argv[1:] if argv is None else argv)

    import uvicorn

    from .app import create_app

    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
    uvicorn.run(create_app(), host=os.environ.get("HOST", "0.0.0.0"), port=int(os.environ.get("PORT", "8787")))


if __name__ == "__main__":
    main()
