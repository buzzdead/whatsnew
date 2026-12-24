"""New shows, followed shows and posters from TVmaze (no account needed)."""

import asyncio
from datetime import date, timedelta
from pathlib import Path

import httpx
from pydantic import TypeAdapter

from whatsnew.adapters import files
from whatsnew.adapters.schemas import EpisodeDto, FoundShowDto, ShowDto
from whatsnew.adapters.tvmaze_api import TvmazeApi
from whatsnew.core.models import Premiere, Show

EPISODES = TypeAdapter(list[EpisodeDto])
FOUND = TypeAdapter(list[FoundShowDto])
SHOW = TypeAdapter(ShowDto)
HOUR = 3600
SETTLED = 7 * 24 * HOUR  # older days hardly change


class TvmazeSchedule:
    def __init__(self, api: TvmazeApi) -> None:
        self._api = api

    async def premieres(self, days: int, countries: tuple[str, ...], refresh: bool = False) -> list[Premiere]:
        today = date.today()
        jobs = [
            self._day(feed, today - timedelta(days=ago), ago, refresh)
            for ago in range(days)
            for feed in (*countries, "web")
        ]
        return [p for day in await asyncio.gather(*jobs) for p in day]

    async def _day(self, feed: str, day: date, ago: int, refresh: bool) -> list[Premiere]:
        path, params = "/schedule/web", {"date": day.isoformat()}
        if feed != "web":
            path, params["country"] = "/schedule", feed
        max_age = 0 if refresh and ago < 4 else HOUR if ago < 4 else SETTLED
        cache = f"schedule/{feed}-{day.isoformat()}.json"
        episodes = await self._api.get(path, params, EPISODES, cache, max_age)
        return [p for e in episodes if (p := e.to_premiere())]


class TvmazeShows:
    def __init__(self, api: TvmazeApi) -> None:
        self._api = api

    async def find(self, name: str) -> list[Show]:
        return [f.show.to_core() for f in await self._api.get("/search/shows", {"q": name}, FOUND)]

    async def show(self, show_id: int, refresh: bool = False) -> Show:
        max_age = 0 if refresh else 3 * HOUR
        params = {"embed": "episodes"}
        dto = await self._api.get(f"/shows/{show_id}", params, SHOW, f"shows/{show_id}.json", max_age)
        return dto.to_core()


class TvmazePosters:
    def __init__(self, folder: Path) -> None:
        self._folder = folder

    async def poster(self, show_id: int, url: str) -> Path | None:
        """None when there is no poster to show; that is never worth an error message."""
        path = self._folder / f"{show_id}.jpg"
        if path.exists():
            return path
        if not url.startswith("https://static.tvmaze.com/"):
            return None
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                res = (await client.get(url)).raise_for_status()
        except httpx.HTTPError:
            return None
        files.write(path, res.content)
        return path
