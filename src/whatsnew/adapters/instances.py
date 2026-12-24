"""Knows whether another whatsnew window is open, so that quitting one does not stop its downloads."""

import sys
from pathlib import Path
from typing import IO


class Instances:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._file: IO[bytes] | None = None

    def join(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._file = self._path.open("ab")
        self._lock(exclusive=False)

    def others_open(self) -> bool:
        return not self._lock(exclusive=True)

    def any_open(self) -> bool:
        """For something that is not a window itself."""
        self.join()
        found = self.others_open()
        self.leave()
        return found

    def leave(self) -> None:
        if self._file:
            self._file.close()
            self._file = None

    def _lock(self, *, exclusive: bool) -> bool:
        if sys.platform == "win32" or self._file is None:
            return True
        import fcntl

        try:
            fcntl.flock(self._file, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True
