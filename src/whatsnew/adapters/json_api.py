"""Asks a web service for JSON, politely: a few calls at a time, patient when told to slow down, and cached."""

import asyncio
from pathlib import Path

import httpx
from pydantic import TypeAdapter, ValidationError

from whatsnew.adapters import files
from whatsnew.core.errors import KeyRefusedError, WhatsnewError

ATTEMPTS = 5


class JsonApi:
    def __init__(self, name: str, base_url: str, cache_dir: Path) -> None:
        self._name = name
        self._cache_dir = cache_dir
        self._slots = asyncio.Semaphore(4)
        self._client = httpx.AsyncClient(base_url=base_url, timeout=20)

    async def close(self) -> None:
        await self._client.aclose()

    async def get[T](
        self,
        path: str,
        params: dict[str, str],
        shape: TypeAdapter[T],
        cache: str = "",
        max_age: float = 0,
        secret: httpx.Auth | None = None,
    ) -> T:
        """`cache` names the file that keeps the answer; one younger than `max_age` seconds is used as is."""
        file = self._cache_dir / cache
        if cache and (kept := files.read_young(file, max_age)) is not None:
            try:
                return shape.validate_json(kept)
            except ValidationError:
                pass  # written by another version of the app
        body = await self._fetch(path, params, secret)
        try:
            answer = shape.validate_json(body)
        except ValidationError as exc:
            raise WhatsnewError(f"{self._name} sent something this app does not understand") from exc
        if cache:
            files.write(file, body)
        return answer

    async def _fetch(self, path: str, params: dict[str, str], secret: httpx.Auth | None) -> bytes:
        try:
            async with self._slots:
                for attempt in range(ATTEMPTS):
                    res = await self._client.get(path, params=params, auth=secret)
                    if res.status_code != 429:
                        break
                    await asyncio.sleep(2 * (attempt + 1))
        except httpx.HTTPError as exc:
            raise WhatsnewError(f"Could not reach {self._name}: {type(exc).__name__}") from exc
        if res.status_code == 401:
            raise KeyRefusedError(f"{self._name} does not accept this key")
        if res.is_error:  # without the address: it can hold a key
            raise WhatsnewError(f"{self._name} answered with error {res.status_code}")
        return res.content
