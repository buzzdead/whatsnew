"""The window: five tabs, and what happens between them."""

from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.widgets import DataTable, Footer, Input, TabbedContent, TabPane

from whatsnew.core.errors import WhatsnewError
from whatsnew.core.following import Following
from whatsnew.core.ports import Downloader, Notifier, Posters, Schedule, SettingsStore, TorrentSearch
from whatsnew.core.settings import Settings
from whatsnew.ui.downloads_pane import DownloadsPane
from whatsnew.ui.favourites_pane import FavouritesPane
from whatsnew.ui.messages import Download, FavouritesChanged, FindTorrents, Loaded, SettingsSaved, Tell
from whatsnew.ui.new_pane import NewPane
from whatsnew.ui.search_pane import SearchPane
from whatsnew.ui.settings_pane import SettingsPane
from whatsnew.ui.transfer_watch import TransferWatch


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
          for key, tab in zip("12345", ("new", "favourites", "search", "downloads", "settings"), strict=True)),
        Binding("slash", "search", "Search"),
        Binding("escape", "tab('new')", "Back"),
        Binding("q", "quit", "Quit"),
    ]  # fmt: skip

    def __init__(
        self,
        *,
        schedule: Schedule,
        posters: Posters,
        following: Following,
        search: TorrentSearch,
        downloader: Downloader,
        notifier: Notifier,
        store: SettingsStore,
        settings: Settings,
        default_folder: str,
    ) -> None:
        super().__init__()
        self._downloader = downloader
        self._following = following
        self._notifier = notifier
        self._settings = settings
        self._new = NewPane(schedule, posters, following, settings)
        self._favourites = FavouritesPane(following)
        self._search = SearchPane(search, settings.quality)
        self._downloads = DownloadsPane(downloader)
        self._settings_pane = SettingsPane(settings, store, default_folder)
        self._watch = TransferWatch(downloader, settings)

    def compose(self) -> ComposeResult:
        with TabbedContent(initial="new"):
            with TabPane("1 New", id="new"):
                yield self._new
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
        self.query_one(TabbedContent).active = name
        if name == "settings":
            self._settings_pane.query(Input).first().focus()
        elif name == "search" and not self._search.query_one(DataTable).row_count:
            self._search.query_one(Input).focus()
        else:
            self.query_one(f"#{name}-table", DataTable).focus()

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
        self._search.look_up(event.query, event.wanted)

    @on(FavouritesChanged)
    def _favourites_changed(self) -> None:
        self._new.fill()
        self._favourites.load()

    @on(SettingsSaved)
    async def _use_settings(self, event: SettingsSaved) -> None:
        before, self._settings = self._settings, event.settings
        if (before.days, before.countries, before.language) != (
            event.settings.days, event.settings.countries, event.settings.language,
        ):  # fmt: skip
            self._new.configure(event.settings)
        self._search.prefer(event.settings.quality)
        self._watch.configure(event.settings)
        try:
            await self._downloader.apply(event.settings)
        except WhatsnewError as exc:
            self.notify(str(exc), severity="error", markup=False)

    @on(Download)
    def _download_picked(self, event: Download) -> None:
        self._download(event)

    @work(group="add")
    async def _download(self, picked: Download) -> None:
        try:
            added = await self._downloader.add(picked.torrent)
        except WhatsnewError as exc:
            self.notify(str(exc), severity="error", markup=False)
            return
        self.notify(picked.torrent.name, title="Downloading" if added else "Already in your list", markup=False)
        if picked.wanted:
            self._following.mark_seen(picked.wanted.show_id, picked.wanted.key)
            self._favourites.load()
        self._watch.poll()

    @on(TransferWatch.Polled)
    def _show_transfers(self, event: TransferWatch.Polled) -> None:
        self._downloads.show(event.transfers)

    @on(Tell)
    async def _tell(self, event: Tell) -> None:
        self.notify(event.body, title=event.title, markup=False)
        if self._settings.notifications:
            await self._notifier.notify(event.title, event.body)
