"""Small files that are replaced whole, so a crash never leaves half of one."""

import os
import tempfile
import time
from pathlib import Path


def write(path: Path, content: bytes) -> None:
    """Only the user can read the result: mkstemp creates it that way."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(content)
        Path(temporary).replace(path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def read_young(path: Path, max_age: float) -> bytes | None:
    try:
        return path.read_bytes() if time.time() - path.stat().st_mtime < max_age else None
    except OSError:
        return None
