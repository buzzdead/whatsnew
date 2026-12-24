"""Start and stop a background process that outlives the app."""

import os
import signal
import subprocess
import sys
from pathlib import Path


def start_detached(command: list[str], log_file: Path) -> "subprocess.Popen[bytes]":
    log_file.parent.mkdir(parents=True, exist_ok=True)
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    with log_file.open("ab") as log:
        return subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            start_new_session=sys.platform != "win32",
            creationflags=flags,
        )


def is_running(pid: int, expected_args: list[str]) -> bool:
    """True only when that pid is still our command, not a stranger that reused the number."""
    try:
        raw = Path("/proc", str(pid), "cmdline").read_bytes()
    except OSError:
        return False  # gone, or a system without /proc: then it is never stopped by pid
    args = raw.decode("utf-8", errors="replace").split("\0")
    return all(arg in args for arg in expected_args)


def stop(pid: int) -> None:
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
