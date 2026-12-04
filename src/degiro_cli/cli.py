"""Command-line interface for read-only Degiro account queries."""

from __future__ import annotations

import asyncio
import getpass
import os
import sys
from typing import Callable, Sequence

import httpx

from degiro_api import DegiroClient, DegiroError

from .session_store import SessionStoreError
from .mixins import (
    AuthenticationMixin,
    CommandMixin,
    OutputMixin,
    ParserMixin,
)


class DegiroCLI(
    ParserMixin,
    OutputMixin,
    AuthenticationMixin,
    CommandMixin,
):
    """CLI operations composed from focused mixins."""


def main(
    argv: Sequence[str] | None = None,
    *,
    client_factory: Callable[[], DegiroClient] | None = None,
) -> int:
    """Run the CLI, returning an exit status suitable for ``sys.exit``."""
    cli = DegiroCLI()
    parser = cli._build_parser()
    args = parser.parse_args(argv)
    username = args.username or os.environ.get("DEGIRO_USERNAME")
    if not username:
        username = input("Degiro username: ").strip()
    if not username:
        print("degiro: username must not be empty.", file=sys.stderr)
        return 2

    factory = client_factory or DegiroClient
    if args.command == "logout":
        try:
            asyncio.run(cli._run_logout(username, factory))
        except (DegiroError, SessionStoreError) as exc:
            print(f"degiro: {exc}", file=sys.stderr)
            return 1
        except httpx.HTTPError:
            print(
                "degiro: network or HTTP transport error while contacting Degiro.",
                file=sys.stderr,
            )
            return 1
        return 0

    def password_provider() -> str:
        password = os.environ.get("DEGIRO_PASSWORD")
        if password is None:
            password = getpass.getpass("Degiro password: ")
        if not password:
            raise DegiroError("password must not be empty.")
        return password

    try:
        asyncio.run(
            cli._run_command(
                args,
                username,
                password_provider,
                factory,
            )
        )
    except (DegiroError, SessionStoreError) as exc:
        print(f"degiro: {exc}", file=sys.stderr)
        return 1
    except httpx.HTTPError:
        print(
            "degiro: network or HTTP transport error while contacting Degiro.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
