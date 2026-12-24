"""Looks for new episodes a few times a day while the app is closed, with a systemd user timer."""

import asyncio
import shutil
import subprocess
from pathlib import Path

from whatsnew.adapters import files
from whatsnew.core.errors import WhatsnewError

NAME = "whatsnew-check"
TIMER = """[Unit]
Description=Look for new episodes of favourite shows

[Timer]
OnCalendar=*-*-* 09,13,17,21:00:00
RandomizedDelaySec=10min
Persistent=true

[Install]
WantedBy=timers.target
"""


def service(program: str) -> str:
    quoted = program.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
    return f"""[Unit]
Description=Look for new episodes of favourite shows

[Service]
Type=oneshot
ExecStart="{quoted}" --check
"""


class SystemdTimer:
    def __init__(self, units: Path, program: str) -> None:
        self._units = units
        self._program = program

    async def switch(self, on: bool) -> None:
        if on:
            files.write(self._units / f"{NAME}.service", service(self._program).encode())
            files.write(self._units / f"{NAME}.timer", TIMER.encode())
            await self._systemctl("daemon-reload")
            await self._systemctl("enable", "--now", f"{NAME}.timer")
        elif (self._units / f"{NAME}.timer").exists():
            await self._systemctl("disable", "--now", f"{NAME}.timer")
            for kind in ("service", "timer"):
                (self._units / f"{NAME}.{kind}").unlink(missing_ok=True)
            await self._systemctl("daemon-reload")

    async def _systemctl(self, *args: str) -> None:
        command = shutil.which("systemctl")
        if command is None:
            raise WhatsnewError("Checking while closed needs systemd")
        proc = await asyncio.create_subprocess_exec(
            command, "--user", *args,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )  # fmt: skip
        _, err = await proc.communicate()
        if proc.returncode:
            raise WhatsnewError(f"systemd said no: {err.decode('utf-8', errors='replace').strip()[:200]}")
