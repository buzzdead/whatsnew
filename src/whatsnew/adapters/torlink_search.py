"""Search through `torlnk search`, which prints one JSON document."""

import asyncio
import subprocess

from pydantic import ValidationError

from whatsnew.adapters.schemas import SearchDto
from whatsnew.core.errors import WhatsnewError
from whatsnew.core.models import SearchReport


class TorlinkSearch:
    def __init__(self, torlnk: str) -> None:
        self._torlnk = torlnk

    async def search(self, query: str, category: str) -> SearchReport:
        args = [self._torlnk, "search", query, "--timeout", "20s"]
        if category != "all":
            args += ["--category", category]
        proc = await asyncio.create_subprocess_exec(
            *args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        try:
            out, err = await proc.communicate()
        except asyncio.CancelledError:
            if proc.returncode is None:
                proc.kill()
            raise
        try:
            return SearchDto.model_validate_json(out).to_core()
        except ValidationError as exc:
            lines = err.decode("utf-8", errors="replace").strip().splitlines()
            raise WhatsnewError(f"torlink search failed: {lines[-1] if lines else 'no output'}") from exc
