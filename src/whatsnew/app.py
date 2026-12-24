"""Wires the adapters into the UI, and cleans up however the window closes."""

import asyncio
import contextlib
import shutil
import signal
import sys

from platformdirs import PlatformDirs, user_downloads_path

from whatsnew.adapters.instances import Instances
from whatsnew.adapters.notifier import DesktopNotifier
from whatsnew.adapters.qbittorrent import Qbittorrent
from whatsnew.adapters.qbittorrent_process import QbittorrentProcess
from whatsnew.adapters.stores import JsonFavourites, JsonSettings
from whatsnew.adapters.torlink_search import TorlinkSearch
from whatsnew.adapters.tvmaze import TvmazePosters, TvmazeSchedule, TvmazeShows
from whatsnew.adapters.tvmaze_api import TvmazeApi
from whatsnew.core.errors import WhatsnewError
from whatsnew.core.following import Following
from whatsnew.ui.tui import WhatsnewApp


def find_program(name: str, install: str) -> str:
    path = shutil.which(name)
    if path is None:
        raise WhatsnewError(f"{name} is not installed: {install}")
    return path


async def run() -> bool:
    """Run until the user quits. True when downloads continue in the background."""
    torlnk = find_program("torlnk", "yay -S torlink")
    nox = find_program("qbittorrent-nox", "sudo pacman -S qbittorrent-nox")
    dirs = PlatformDirs(appname="whatsnew", appauthor=False)
    store = JsonSettings(dirs.user_config_path / "settings.json")
    settings = store.load()
    api = TvmazeApi(dirs.user_cache_path)
    downloader = Qbittorrent(QbittorrentProcess(nox, dirs.user_data_path / "qbittorrent", dirs.user_state_path), settings)
    instances = Instances(dirs.user_state_path / "open.lock")
    instances.join()
    ui = WhatsnewApp(
        schedule=TvmazeSchedule(api),
        posters=TvmazePosters(dirs.user_cache_path / "posters"),
        following=Following(JsonFavourites(dirs.user_data_path / "favourites.json"), TvmazeShows(api)),
        search=TorlinkSearch(torlnk),
        downloader=downloader,
        notifier=DesktopNotifier(),
        store=store,
        settings=settings,
        default_folder=str(user_downloads_path()),
    )
    try:
        await run_until_closed(ui)
    finally:
        await api.close()
        still_running = await downloader.close(others_open=instances.others_open())
    return still_running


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
