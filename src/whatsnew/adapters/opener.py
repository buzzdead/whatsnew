"""Opens downloads with the programs the desktop uses for them."""

import asyncio
import shutil
import subprocess
import sys
from pathlib import Path

from whatsnew.core.errors import WhatsnewError

VIDEOS = frozenset([".mkv", ".mp4", ".avi", ".m4v", ".mov", ".webm", ".ts", ".m2ts", ".wmv", ".mpg", ".mpeg", ".flv", ".ogv"])


def biggest_video(path: Path) -> Path | None:
    """Only ever a video: whatever else a torrent holds is never opened."""
    files = path.rglob("*") if path.is_dir() else [path]
    videos = [f for f in files if f.suffix.lower() in VIDEOS and f.is_file()]
    return max(videos, key=lambda f: f.stat().st_size, default=None)


class DesktopOpener:
    async def play(self, path: str) -> None:
        video = await asyncio.to_thread(biggest_video, Path(path)) if path else None
        if video is None:
            raise WhatsnewError("There is no video here; was it moved?")
        self._open(video)

    async def show_folder(self, path: str) -> None:
        folder = Path(path) if Path(path).is_dir() else Path(path).parent
        if not path or not folder.is_dir():
            raise WhatsnewError("That folder does not exist any more")
        self._open(folder)

    @staticmethod
    def _open(path: Path) -> None:
        command = shutil.which("xdg-open") or shutil.which("open")
        if command is None:
            raise WhatsnewError("xdg-open is not installed: sudo pacman -S xdg-utils")
        subprocess.Popen(
            [command, str(path.resolve())],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=sys.platform != "win32",
        )
