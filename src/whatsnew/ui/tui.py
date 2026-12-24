"""The window: five tabs, and what happens between them."""

from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.widgets import DataTable, Footer, Input, TabbedContent, TabPane

from whatsnew.core.errors import WhatsnewError
from whatsnew.core.following import Following
from whatsnew.core.models import Wanted
from whatsnew.core.oversight import Oversight
from whatsnew.core.ports import (
    BackgroundCheck,
    Downloader,
    MovieGuide,
    Notifier,
    Opener,
    Posters,
    Schedule,
    SettingsStore,
    TorrentSearch,
)
from whatsnew.core.release import folder_for
from whatsnew.core.settings import Settings
from whatsnew.core.watchlist import Watchlist
from whatsnew.ui.downloads_pane import DownloadsPane
from whatsnew.ui.favourites_pane import FavouritesPane
from whatsnew.ui.messages import Download, FavouritesChanged, FindTorrents, Loaded, SettingsSaved, Tell
from whatsnew.ui.movies_pane import MoviesPane
from whatsnew.ui.new_page import NewPage
from whatsnew.ui.new_pane import NewPane
from whatsnew.ui.search_pane import SearchPane
from whatsnew.ui.settings_pane import SettingsPane
from whatsnew.ui.transfer_watch import TransferWatch

TABS = ("new", "favourites", "search", "downloads", "settings")


def listing(s: Settings) -> tuple[object, ...]:
    """The settings that decide what the first page shows."""
    return (s.days, s.countries, s.language, s.tmdb_key)


class WhatsnewApp(App[None]):
    TITLE = "whatsnew"
    CSS = """
    .status { color: $text-muted; padding: 0 1; height: 1; margin-bottom: 1; }
    TabbedContent { height: 1fr; }
    TabPane { padding: 1 1 0 1; }
    DataTable { height: 1fr; }
    """
    BINDINGS = [
        *(Binding(key, f"tab('{tab}')", tab, show=False)
          for key, tab in zip("12345", TABS, strict=True)),
        Binding("slash", "search", "Search"),
        Binding("left", "turn(-1)", "Previous page", show=False, priority=True),
        Binding("right", "turn(1)", "Next page", show=False, priority=True),
        Binding("escape", "leave", "Back"),
        Binding("q", "quit", "Quit"),
    ]  # fmt: skip

    def __init__(
        self,
        *,
        schedule: Schedule,
        movies: MovieGuide,
        posters: Posters,
        following: Following,
        watchlist: Watchlist,
        search: TorrentSearch,
        downloader: Downloader,
        notifier: Notifier,
        opener: Opener,
        background: BackgroundCheck,
        store: SettingsStore,
        settings: Settings,
        default_folder: str,
    ) -> None:
        super().__init__()
        self._downloader = downloader
        self._following = following
        self._watchlist = watchlist
        self._notifier = notifier
        self._background = background
        self._settings = settings
        self._new = NewPane(schedule, posters, following, settings)
        self._page = NewPage(self._new, MoviesPane(movies, posters, watchlist, settings))
        self._favourites = FavouritesPane(following, watchlist)
        self._search = SearchPane(search, settings.quality)
        self._downloads = DownloadsPane(downloader, opener)
        self._settings_pane = SettingsPane(settings, store, default_folder)
        self._watch = TransferWatch(Oversight(downloader, following, watchlist), settings)

    def compose(self) -> ComposeResult:
        with TabbedContent(initial="new"):
            with TabPane("1 New", id="new"):
                yield self._page
            with TabPane("2 Favourites", id="favourites"):
                yield self._favourites
            with TabPane("3 Search", id="search"):
                yield self._search
            with TabPane("4 Downloads", id="downloads"):
                yield self._downloads
            with TabPane("5 Settings", id="settings"):
                yield self._settings_pane
        yield self._watch
        yield Footer()

    def on_mount(self) -> None:
        if self._settings.theme in self.available_themes:
            self.theme = self._settings.theme
        self.watch(self, "theme", self._settings_pane.remember_theme, init=False)
        self._new.query_one(DataTable).focus()

    def action_tab(self, name: str) -> None:
        """Never lands in a text field, so that the number keys keep working."""
        self.query_one(TabbedContent).active = name
        if name == "settings":
            self._settings_pane.focus()
        elif name == "new":
            self._page.focus_list()
        else:
            self.query_one(f"#{name}-table", DataTable).focus()

    def action_turn(self, step: int) -> None:
        """The next or previous page, round and round. In a text field with text the arrows move the cursor."""
        field = self.focused
        if isinstance(field, Input) and field.value:
            if step < 0:
                field.action_cursor_left()
            else:
                field.action_cursor_right()
            return
        here = TABS.index(self.query_one(TabbedContent).active)
        self.action_tab(TABS[(here + step) % len(TABS)])

    def action_leave(self) -> None:
        """Out of a text field first, then to the first page."""
        typing = isinstance(self.focused, Input)
        self.action_tab(self.query_one(TabbedContent).active if typing else "new")

    def action_search(self) -> None:
        self.action_tab("search")
        self._search.query_one(Input).focus()

    @on(Loaded)
    def _focus_list(self, event: Loaded) -> None:
        if self.query_one(TabbedContent).active == event.tab and len(self.screen_stack) == 1:
            self.action_tab(event.tab)

    @on(FindTorrents)
    def _find_torrents(self, event: FindTorrents) -> None:
        self.action_tab("search")
        self._search.look_up(event.query, event.wanted, event.category)

    @on(FavouritesChanged)
    def _favourites_changed(self) -> None:
        self._page.fill()
        self._favourites.load()

    @on(SettingsSaved)
    async def _use_settings(self, event: SettingsSaved) -> None:
        before, self._settings = self._settings, event.settings
        self._watchlist.configure(event.settings)
        if listing(before) != listing(event.settings):
            self._page.configure(event.settings)
        self._search.prefer(event.settings.quality)
        self._watch.configure(event.settings)
        try:
            await self._downloader.apply(event.settings)
            if before.background_check != event.settings.background_check:
                await self._background.switch(event.settings.background_check)
        except WhatsnewError as exc:
            self.notify(str(exc), severity="error", markup=False)

    @on(Download)
    def _download_picked(self, event: Download) -> None:
        self._download(event)

    @work(group="add")
    async def _download(self, picked: Download) -> None:
        try:
            show = picked.wanted if isinstance(picked.wanted, Wanted) else None
            folder = folder_for(picked.torrent.name, show) if self._settings.tidy_folders else ""
            added = await self._downloader.add(picked.torrent, folder)
        except WhatsnewError as exc:
            self.notify(str(exc), severity="error", markup=False)
            return
        self.notify(picked.torrent.name, title="Downloading" if added else "Already in your list", markup=False)
        if isinstance(picked.wanted, Wanted):
            self._following.track(picked.torrent.info_hash, picked.torrent.name, picked.wanted)
        elif picked.wanted:
            self._watchlist.track(picked.wanted.movie_id, picked.torrent.info_hash)
        if picked.wanted:
            self._favourites.load()
        self._watch.poll()

    @on(TransferWatch.Polled)
    def _show_transfers(self, event: TransferWatch.Polled) -> None:
        self._downloads.show(event.transfers)

    @on(Tell)
    async def _tell(self, event: Tell) -> None:
        kind, seconds = ("error", 30) if event.danger else ("information", 5)
        self.notify(event.body, title=event.title, severity=kind, timeout=seconds, markup=False)  # type: ignore[arg-type]
        if self._settings.notifications:
            await self._notifier.notify(event.title, event.body)
