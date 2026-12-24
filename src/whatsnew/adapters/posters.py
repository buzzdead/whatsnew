"""Poster files, fetched once and kept for a while."""

from pathlib import Path

import httpx

from whatsnew.adapters import files

HOSTS = ("https://static.tvmaze.com/", "https://image.tmdb.org/")
KEEP_SECONDS = 150 * 86400  # TMDB allows six months at most


class PosterFiles:
    def __init__(self, folder: Path) -> None:
        self._folder = folder

    async def poster(self, name: str, url: str) -> Path | None:
        """None when there is no poster to show; that is never worth an error message."""
        path = self._folder / f"{name}.jpg"
        if files.read_young(path, KEEP_SECONDS) is not None:
            return path
        if not url.startswith(HOSTS):
            return None
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                res = (await client.get(url)).raise_for_status()
        except httpx.HTTPError:
            return None
        files.write(path, res.content)
        return path
