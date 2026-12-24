"""Runs qbittorrent-nox in the background with a profile of its own, away from the user's qBittorrent."""

import asyncio
import base64
import configparser
import hashlib
import io
import os
import secrets
import socket
import subprocess
from dataclasses import dataclass
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from whatsnew.adapters import files
from whatsnew.adapters.process import is_running, start_detached, stop

USER = "whatsnew"
STOP_SECONDS = 10


@dataclass(frozen=True, slots=True)
class Session:
    """How to reach the running qBittorrent; the password is new at every start."""

    pid: int
    port: int
    password: str


SESSION = TypeAdapter(Session)


class QbittorrentProcess:
    def __init__(self, program: str, profile: Path, state_dir: Path) -> None:
        self._command = [program, f"--profile={profile}", "--confirm-legal-notice"]
        self._config = profile / "qBittorrent" / "config" / "qBittorrent.conf"
        self._session_file = state_dir / "qbittorrent.json"
        self.log_file = state_dir / "qbittorrent.log"

    @property
    def used_before(self) -> bool:
        return self._config.exists()

    def session(self) -> Session | None:
        """The running one, also when an earlier whatsnew started it."""
        try:
            session = SESSION.validate_json(self._session_file.read_bytes())
        except (OSError, ValidationError):
            return None
        return session if is_running(session.pid, self._command[1:2]) else None

    def start(self) -> tuple["subprocess.Popen[bytes]", Session]:
        port, password = free_port(), secrets.token_urlsafe(24)
        self._configure(port, password)
        proc = start_detached(self._command, self.log_file)
        session = Session(proc.pid, port, password)
        files.write(self._session_file, SESSION.dump_json(session))
        return proc, session

    async def stop(self) -> None:
        session = self.session()
        if session is None:
            return
        stop(session.pid)
        for _ in range(STOP_SECONDS * 10):
            if self.session() is None:
                break
            await asyncio.sleep(0.1)

    def _configure(self, port: int, password: str) -> None:
        """Set how it is reached, and keep everything else qBittorrent wrote there."""
        config = configparser.ConfigParser(interpolation=None, delimiters=("=",), strict=False)
        config.optionxform = str  # type: ignore[assignment, method-assign]
        config.read(self._config, encoding="utf-8")
        if not config.has_section("WebUI"):
            config.add_section("WebUI")
        config["WebUI"].update(
            {
                "Address": "127.0.0.1",
                "Port": str(port),
                "Username": USER,
                "Password_PBKDF2": password_hash(password),
                "ServerDomains": "127.0.0.1",
                "UseUPnP": "false",
            }
        )
        text = io.StringIO()
        config.write(text, space_around_delimiters=False)
        files.write(self._config, text.getvalue().encode())


def password_hash(password: str) -> str:
    salt = os.urandom(16)
    key = hashlib.pbkdf2_hmac("sha512", password.encode(), salt, 100_000, 64)
    return f'"@ByteArray({base64.b64encode(salt).decode()}:{base64.b64encode(key).decode()})"'


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])
