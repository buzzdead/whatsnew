"""Movies the user waits for: when they come out for home viewing, and whether they are downloaded."""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date

from whatsnew.core.models import Movie, Transfer, WatchedMovie
from whatsnew.core.ports import MovieGuide, WatchlistStore
from whatsnew.core.settings import Settings

APPEAR_SECONDS = 60  # a download can take a moment to show up in the list


@dataclass(frozen=True, slots=True)
class Awaited:
    movie: WatchedMovie
    out: bool

    @property
    def ready(self) -> bool:
        return self.out and not self.movie.got and not self.movie.transfer_id


class Watchlist:
    """Like `Following`, it reads the stored list again before every change."""

    def __init__(self, store: WatchlistStore, guide: MovieGuide, settings: Settings) -> None:
        self._store = store
        self._guide = guide
        self._settings = settings
        self._movies = {m.movie_id: m for m in store.load()}

    def __contains__(self, movie_id: int) -> bool:
        return movie_id in self._movies

    def configure(self, settings: Settings) -> None:
        self._settings = settings

    async def find(self, name: str) -> list[Movie]:
        """Nothing without a key: shows can still be found then."""
        return await self._guide.find(self._settings.tmdb_key, name) if self._settings.tmdb_key else []

    async def add(self, movie_id: int, title: str) -> None:
        released = await self._release(movie_id, "", refresh=False)
        self._read()
        self._movies[movie_id] = WatchedMovie(movie_id, title, released, told=is_out(released))
        self._save()

    def remove(self, movie_id: int) -> None:
        self._read()
        self._movies.pop(movie_id, None)
        self._save()

    def mark_got(self, movie_id: int) -> None:
        self._change(movie_id, lambda m: replace(m, got=True, transfer_id=""))

    def track(self, movie_id: int, transfer_id: str) -> None:
        self._change(movie_id, lambda m: replace(m, transfer_id=transfer_id.lower(), since=time.time()))

    def settle(self, transfers: list[Transfer]) -> bool:
        """A finished download is got, and one that is gone from the list is not. True on a change."""
        listed = {t.id.lower(): t for t in transfers}
        changed = False
        for m in list(self._movies.values()):
            transfer = listed.get(m.transfer_id)
            if not m.transfer_id:
                continue
            if transfer and transfer.done:
                self.mark_got(m.movie_id)
            elif transfer is None and time.time() - m.since > APPEAR_SECONDS:
                self._change(m.movie_id, lambda m: replace(m, transfer_id=""))
            else:
                continue
            changed = True
        return changed

    async def overview(self, refresh: bool = False) -> list[Awaited]:
        """With the dates as they are now: they move, and many are only set late."""
        self._read()
        waiting = [m for m in self._movies.values() if not m.got]
        dates = await asyncio.gather(*(self._release(m.movie_id, m.released, refresh=refresh) for m in waiting))
        for m, released in zip(waiting, dates, strict=True):
            if released != m.released:
                self._change(m.movie_id, lambda m, released=released: replace(m, released=released))  # type: ignore[misc]
        return [Awaited(m, is_out(m.released)) for m in self._movies.values()]

    def news(self, overview: list[Awaited]) -> list[WatchedMovie]:
        """Movies that came out and were not mentioned before; each is returned once."""
        self._read()
        found = []
        for a in overview:
            current = self._movies.get(a.movie.movie_id)
            if a.ready and current and not current.told:
                found.append(current)
                self._change(current.movie_id, lambda m: replace(m, told=True))
        return found

    async def _release(self, movie_id: int, known: str, *, refresh: bool) -> str:
        s = self._settings
        if not s.tmdb_key:
            return known
        country = s.countries[0] if s.countries else "US"
        return await self._guide.home_release(s.tmdb_key, movie_id, country, refresh=refresh)

    def _change(self, movie_id: int, change: Callable[[WatchedMovie], WatchedMovie]) -> None:
        self._read()
        if movie := self._movies.get(movie_id):
            self._movies[movie_id] = change(movie)
            self._save()

    def _read(self) -> None:
        self._movies = {m.movie_id: m for m in self._store.load()}

    def _save(self) -> None:
        self._store.save(list(self._movies.values()))


def is_out(released: str) -> bool:
    return bool(released) and released <= date.today().isoformat()
