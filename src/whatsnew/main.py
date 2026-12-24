import argparse
import asyncio
import contextlib
import sys

from whatsnew.app import check, run
from whatsnew.core.errors import WhatsnewError


def main() -> None:
    parser = argparse.ArgumentParser(prog="whatsnew", description="Find and download TV shows, movies and anime, and follow new shows.")
    parser.add_argument("--check", action="store_true", help="only notify about new episodes, without a window")
    options = parser.parse_args()
    still_running = False
    try:
        if options.check:
            asyncio.run(check())
        else:
            still_running = asyncio.run(run())
    except WhatsnewError as exc:
        sys.exit(f"whatsnew: {exc}")
    if still_running:
        with contextlib.suppress(OSError):  # the terminal may be gone
            print("Downloads continue in the background. Open whatsnew again to see them.")
