import asyncio
from dataclasses import replace
from pathlib import Path

from whatsnew.core.errors import KeyRefusedError
from whatsnew.core.following import Following
from whatsnew.core.models import (
    Episode,
    Favourite,
    Movie,
    Premiere,
    SearchReport,
    Show,
    Torrent,
    Transfer,
    WatchedMovie,
)
from whatsnew.core.settings import Settings
from whatsnew.core.watchlist import Watchlist
from whatsnew.ui.tui import WhatsnewApp

SHOW = Premiere(1, "Law & Order: Ünit [X]", 1, "2026-12-20", "Scripted", "English", ("Drama",), "NBC", 7.5, "Cops.", "u")
SHOWS = [
    SHOW,
    replace(SHOW, show_id=2, name="Older", airdate="2026-12-01"),
    replace(SHOW, show_id=3, name="Returning", season=4),
    replace(SHOW, show_id=4, name="Chatter", kind="Talk Show"),
    replace(SHOW, show_id=5, name="Лиля", language="Russian"),
]
TORRENTS = (
    Torrent("a" * 40, "Show [1080p] [/bold]", 5_000_000_000, 3, 1, "eztv", "magnet:?a", added=1),
    Torrent("b" * 40, "Show 720p", 700_000_000, 90, 1, "tpb-tv", "magnet:?b", added=2),
)
EPISODES = (
    Episode(1, 1, "One", "2020-01-01", "2020-01-01T20:00:00+00:00"),
    Episode(1, 2, "Two", "2020-01-08", "2020-01-08T20:00:00+00:00"),
    Episode(1, 3, "Three", "2999-01-01", "2999-01-01T20:00:00+00:00"),
)


MOVIES = [
    Movie(1, "Old: Part [One]", "2026-12-01", "English", ("Drama",), 7.5, "Story.", "u"),
    Movie(2, "Newest", "2026-12-20", "English", (), None, "", "u"),
    Movie(3, "Nyeste", "2026-12-21", "Norwegian", (), 6, "", "u"),
]


class FakeSchedule:
    def __init__(self, delay: float = 0) -> None:
        self.delay = delay
        self.asked: list[tuple[int, tuple[str, ...]]] = []

    async def premieres(self, days: int, countries: tuple[str, ...], refresh: bool = False) -> list[Premiere]:
        self.asked.append((days, countries))
        await asyncio.sleep(self.delay)
        return SHOWS


class FakeGuide:
    async def find(self, name: str) -> list[Show]:
        return [Show(9, "Found [it]", "Running", "2019-01-01", "HBO")]

    async def show(self, show_id: int, refresh: bool = False) -> Show:
        return Show(show_id, "Any", "Running", "2020-01-01", "HBO", EPISODES)


class FakeMovies:
    def __init__(self) -> None:
        self.asked: list[tuple[str, bool]] = []
        self.dates = {1: "2026-12-01", 2: "2999-01-01", 3: ""}

    async def find(self, key: str, name: str) -> list[Movie]:
        return [Movie(3, "Wanted [film]", "2026-11-01", "", (), None, "", "")]

    async def home_release(self, key: str, movie_id: int, country: str, *, refresh: bool = False) -> str:
        return self.dates[movie_id]

    async def releases(
        self, key: str, days: int, country: str, *, upcoming: bool, refresh: bool = False
    ) -> list[Movie]:
        self.asked.append((key, upcoming))
        if key == "wrong":
            raise KeyRefusedError("TMDB does not accept this key")
        return MOVIES


class FakePosters:
    async def poster(self, name: str, url: str) -> Path | None:
        return None


class FakeSearch:
    def __init__(self) -> None:
        self.asked: list[tuple[str, str]] = []

    async def search(self, query: str, category: str) -> SearchReport:
        self.asked.append((query, category))
        return SearchReport(TORRENTS, ("bittorrented",))


class FakeDownloader:
    def __init__(self) -> None:
        self.items: list[Transfer] = []
        self.done: list[tuple[str, str]] = []
        self.applied: list[Settings] = []
        self.folders: list[str] = []
        self.contents = ["Show/video.mkv"]

    async def add(self, torrent: Torrent, folder: str) -> bool:
        self.folders.append(folder)
        self.items.append(Transfer(torrent.info_hash, torrent.name, "downloading", False, 0.25, 3e6, 0, 4, 0, 100))
        return True

    async def transfers(self) -> list[Transfer]:
        return list(self.items)

    async def pause(self, transfer_id: str) -> None:
        self.done.append(("pause", transfer_id))

    async def resume(self, transfer_id: str) -> None:
        self.done.append(("resume", transfer_id))

    async def remove(self, transfer_id: str) -> None:
        self.done.append(("remove", transfer_id))

    async def files(self, transfer_id: str) -> list[str]:
        return self.contents

    async def mark_checked(self, transfer_id: str) -> None:
        self.items = [replace(t, checked=True) if t.id == transfer_id else t for t in self.items]

    async def apply(self, settings: Settings) -> None:
        self.applied.append(settings)


class FakeOpener:
    def __init__(self) -> None:
        self.opened: list[tuple[str, str]] = []

    async def play(self, path: str) -> None:
        self.opened.append(("play", path))

    async def show_folder(self, path: str) -> None:
        self.opened.append(("folder", path))


class FakeBackground:
    def __init__(self) -> None:
        self.switched: list[bool] = []

    async def switch(self, on: bool) -> None:
        self.switched.append(on)


class FakeNotifier:
    def __init__(self) -> None:
        self.sent: list[str] = []

    async def notify(self, title: str, body: str) -> None:
        self.sent.append(title)


class MemoryStore[T]:
    def __init__(self, value: T) -> None:
        self.value = value

    def load(self) -> T:
        return self.value

    def save(self, value: T) -> None:
        self.value = value


class Rig:
    """The whole app on fakes."""

    def __init__(self, *, favourites: list[Favourite] | None = None, delay: float = 0, tmdb_key: str = "") -> None:
        self.schedule = FakeSchedule(delay)
        self.movies = FakeMovies()
        self.search = FakeSearch()
        self.downloader = FakeDownloader()
        self.notifier = FakeNotifier()
        self.opener = FakeOpener()
        self.background = FakeBackground()
        self.settings = MemoryStore(Settings(tmdb_key=tmdb_key))
        self.favourites = MemoryStore(favourites or [])
        self.watched: MemoryStore[list[WatchedMovie]] = MemoryStore([])
        self.app = WhatsnewApp(
            schedule=self.schedule,
            movies=self.movies,
            posters=FakePosters(),
            following=Following(self.favourites, FakeGuide()),
            watchlist=Watchlist(self.watched, self.movies, self.settings.value),
            search=self.search,
            downloader=self.downloader,
            notifier=self.notifier,
            opener=self.opener,
            background=self.background,
            store=self.settings,
            settings=self.settings.value,
            default_folder="downloads",
        )
