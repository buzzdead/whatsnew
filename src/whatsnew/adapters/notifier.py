"""Desktop notifications through notify-send; silent where that does not exist."""

import asyncio
import html
import shutil
import subprocess


class DesktopNotifier:
    def __init__(self) -> None:
        self._command = shutil.which("notify-send")

    async def notify(self, title: str, body: str) -> None:
        if self._command is None:
            return
        proc = await asyncio.create_subprocess_exec(
            self._command, "--app-name=whatsnew", "--icon=whatsnew", "--", title, html.escape(body, quote=False),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )  # fmt: skip
        await proc.wait()
