"""One TVmaze request at a time, politely: it allows about 20 calls per 10 seconds."""

import asyncio
from pathlib import Path

import httpx
from pydantic import TypeAdapter, ValidationError

from whatsnew.adapters import files
from whatsnew.core.errors import WhatsnewError

API = "https://api.tvmaze.com"
ATTEMPTS = 5


class TvmazeApi:
    def __init__(self, cache_dir: Path) -> None:
        self._cache_dir = cache_dir
        self._slots = asyncio.Semaphore(4)
        self._client = httpx.AsyncClient(base_url=API, timeout=20)

    async def close(self) -> None:
        await self._client.aclose()

    async def get[T](
        self, path: str, params: dict[str, str], shape: TypeAdapter[T], cache: str = "", max_age: float = 0
    ) -> T:
        """`cache` names the file that keeps the answer; one younger than `max_age` seconds is used as is."""
        file = self._cache_dir / cache
        if cache and (kept := files.read_young(file, max_age)) is not None:
            try:
                return shape.validate_json(kept)
            except ValidationError:
                pass  # written by another version of the app
        body = await self._fetch(path, params)
        try:
            answer = shape.validate_json(body)
        except ValidationError as exc:
            raise WhatsnewError("TVmaze sent something this app does not understand") from exc
        if cache:
            files.write(file, body)
        return answer

    async def _fetch(self, path: str, params: dict[str, str]) -> bytes:
        try:
            async with self._slots:
                for attempt in range(ATTEMPTS):
                    res = await self._client.get(path, params=params)
                    if res.status_code != 429:
                        break
                    await asyncio.sleep(2 * (attempt + 1))
                return res.raise_for_status().content
        except httpx.HTTPError as exc:
            raise WhatsnewError(f"Could not reach TVmaze: {exc or type(exc).__name__}") from exc
