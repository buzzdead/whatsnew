"""Wires the adapters together, for the window and for the check while it is closed."""

import asyncio
import contextlib
import shutil
import signal
import sys
from dataclasses import dataclass
from pathlib import Path

from platformdirs import PlatformDirs, user_config_path, user_downloads_path

from whatsnew.adapters.instances import Instances
from whatsnew.adapters.json_api import JsonApi
from whatsnew.adapters.notifier import DesktopNotifier
from whatsnew.adapters.opener import DesktopOpener
from whatsnew.adapters.posters import PosterFiles
from whatsnew.adapters.qbittorrent import Qbittorrent
from whatsnew.adapters.qbittorrent_process import QbittorrentProcess
from whatsnew.adapters.stores import JsonFavourites, JsonSettings, JsonWatchlist
from whatsnew.adapters.systemd_timer import SystemdTimer
from whatsnew.adapters.tmdb import BASE_URL as TMDB
from whatsnew.adapters.tmdb import TmdbMovies
from whatsnew.adapters.torlink_search import TorlinkSearch
from whatsnew.adapters.tvmaze import BASE_URL as TVMAZE
from whatsnew.adapters.tvmaze import TvmazeSchedule, TvmazeShows
from whatsnew.core.errors import WhatsnewError
from whatsnew.core.following import Following
from whatsnew.core.oversight import Oversight
from whatsnew.core.settings import Settings
from whatsnew.core.watchlist import Watchlist
from whatsnew.ui.tui import WhatsnewApp


def find_program(name: str, install: str) -> str:
    path = shutil.which(name)
    if path is None:
        raise WhatsnewError(f"{name} is not installed: {install}")
    return path


@dataclass(frozen=True, slots=True)
class Parts:
    """What the window and the background check share."""

    dirs: PlatformDirs
    store: JsonSettings
    settings: Settings
    api: JsonApi
    tmdb: JsonApi
    movies: TmdbMovies
    following: Following
    watchlist: Watchlist
    process: QbittorrentProcess
    downloader: Qbittorrent
    instances: Instances

    async def close(self) -> None:
        await self.api.close()
        await self.tmdb.close()


def assemble() -> Parts:
    nox = find_program("qbittorrent-nox", "sudo pacman -S qbittorrent-nox")
    dirs = PlatformDirs(appname="whatsnew", appauthor=False)
    store = JsonSettings(dirs.user_config_path / "settings.json")
    settings = store.load()
    api = JsonApi("TVmaze", TVMAZE, dirs.user_cache_path)
    process = QbittorrentProcess(nox, dirs.user_data_path / "qbittorrent", dirs.user_state_path)
    tmdb = JsonApi("TMDB", TMDB, dirs.user_cache_path)
    movies = TmdbMovies(tmdb)
    return Parts(
        dirs=dirs,
        store=store,
        settings=settings,
        api=api,
        tmdb=tmdb,
        movies=movies,
        watchlist=Watchlist(JsonWatchlist(dirs.user_data_path / "movies.json"), movies, settings),
        following=Following(JsonFavourites(dirs.user_data_path / "favourites.json"), TvmazeShows(api)),
        process=process,
        downloader=Qbittorrent(process, settings),
        instances=Instances(dirs.user_state_path / "open.lock"),
    )


async def run() -> bool:
    """Run until the user quits. True when downloads continue in the background."""
    torlnk = find_program("torlnk", "yay -S torlink")
    parts = assemble()
    parts.instances.join()
    program = shutil.which("whatsnew") or str(Path(sys.argv[0]).resolve())
    ui = WhatsnewApp(
        schedule=TvmazeSchedule(parts.api),
        movies=parts.movies,
        posters=PosterFiles(parts.dirs.user_cache_path / "posters"),
        following=parts.following,
        watchlist=parts.watchlist,
        search=TorlinkSearch(torlnk),
        downloader=parts.downloader,
        notifier=DesktopNotifier(),
        opener=DesktopOpener(),
        background=SystemdTimer(user_config_path() / "systemd" / "user", program),
        store=parts.store,
        settings=parts.settings,
        default_folder=str(user_downloads_path()),
    )
    try:
        await run_until_closed(ui)
    finally:
        await parts.close()
        still_running = await parts.downloader.close(others_open=parts.instances.others_open())
    return still_running


async def check() -> None:
    """Without a window: tell about new episodes, and look after downloads that were left running."""
    parts = assemble()
    if parts.instances.any_open():
        return  # the window does all of this itself
    try:
        alerts: list[tuple[str, str]] = []
        if parts.process.session():
            found = await Oversight(parts.downloader, parts.following, parts.watchlist).look()
            alerts += [(a.title, a.body) for a in found.alerts]
        news = parts.following.news(await parts.following.overview(refresh=True))
        alerts += [(f"New episode of {name}", f"{e.code} {e.name}") for name, e in news]
        movies = parts.watchlist.news(await parts.watchlist.overview(refresh=True))
        alerts += [("Movie out now", m.title) for m in movies]
        if parts.settings.notifications:
            for title, body in alerts:
                await DesktopNotifier().notify(title, body)
    finally:
        await parts.close()
        await parts.downloader.close(others_open=parts.instances.any_open())


async def run_until_closed(ui: WhatsnewApp) -> None:
    """Closing the terminal window sends a signal; treat it like pressing q."""
    running = asyncio.create_task(ui.run_async())
    closed = asyncio.Event()
    if sys.platform != "win32":
        for name in (signal.SIGHUP, signal.SIGTERM):
            asyncio.get_running_loop().add_signal_handler(name, closed.set)
    waiting = asyncio.create_task(closed.wait())
    await asyncio.wait({running, waiting}, return_when=asyncio.FIRST_COMPLETED)
    waiting.cancel()
    if closed.is_set():
        running.cancel()  # there is no terminal left to say goodbye to
        with contextlib.suppress(asyncio.CancelledError, OSError):
            await running
    else:
        await running
