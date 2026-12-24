"""What the app needs from the outside world."""

from pathlib import Path
from typing import Protocol

from whatsnew.core.models import (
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


class Schedule(Protocol):
    async def premieres(self, days: int, countries: tuple[str, ...], refresh: bool = False) -> list[Premiere]: ...


class ShowGuide(Protocol):
    async def find(self, name: str) -> list[Show]: ...

    async def show(self, show_id: int, refresh: bool = False) -> Show:
        """The show with its episodes."""
        ...


class MovieGuide(Protocol):
    async def releases(
        self, key: str, days: int, country: str, *, upcoming: bool, refresh: bool = False
    ) -> list[Movie]: ...

    async def find(self, key: str, name: str) -> list[Movie]: ...

    async def home_release(self, key: str, movie_id: int, country: str, *, refresh: bool = False) -> str:
        """The first digital or disc release, empty while there is no date."""
        ...


class Posters(Protocol):
    async def poster(self, name: str, url: str) -> Path | None: ...


class TorrentSearch(Protocol):
    async def search(self, query: str, category: str) -> SearchReport: ...


class Downloader(Protocol):
    async def add(self, torrent: Torrent, folder: str) -> bool:
        """Into `folder` inside the download folder. False when it was in the list already."""
        ...

    async def transfers(self) -> list[Transfer]: ...

    async def pause(self, transfer_id: str) -> None: ...

    async def resume(self, transfer_id: str) -> None: ...

    async def remove(self, transfer_id: str) -> None:
        """Take it off the list; the files stay."""
        ...

    async def files(self, transfer_id: str) -> list[str]:
        """Empty while the torrent has not told yet."""
        ...

    async def mark_checked(self, transfer_id: str) -> None: ...

    async def apply(self, settings: Settings) -> None: ...


class FavouriteStore(Protocol):
    def load(self) -> list[Favourite]: ...

    def save(self, favourites: list[Favourite]) -> None: ...


class WatchlistStore(Protocol):
    def load(self) -> list[WatchedMovie]: ...

    def save(self, movies: list[WatchedMovie]) -> None: ...


class SettingsStore(Protocol):
    def load(self) -> Settings: ...

    def save(self, settings: Settings) -> None: ...


class Opener(Protocol):
    async def play(self, path: str) -> None:
        """Open the video at `path`, or the biggest one in that folder."""
        ...

    async def show_folder(self, path: str) -> None: ...


class BackgroundCheck(Protocol):
    async def switch(self, on: bool) -> None: ...


class Notifier(Protocol):
    async def notify(self, title: str, body: str) -> None: ...
