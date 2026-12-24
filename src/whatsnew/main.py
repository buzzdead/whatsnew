import argparse
import asyncio
import contextlib
import sys

from whatsnew.app import run
from whatsnew.core.errors import WhatsnewError


def main() -> None:
    argparse.ArgumentParser(prog="whatsnew", description="See new TV shows, follow them and download them.").parse_args()
    try:
        still_running = asyncio.run(run())
    except WhatsnewError as exc:
        sys.exit(f"whatsnew: {exc}")
    if still_running:
        with contextlib.suppress(OSError):  # the terminal may be gone
            print("Downloads continue in the background. Open whatsnew again to see them.")
