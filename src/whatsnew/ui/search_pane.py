"""Search for torrents and pick one to download."""

from rich.text import Text
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.widgets import DataTable, Input, Static

from whatsnew.core.errors import WhatsnewError
from whatsnew.core.models import Torrent, Wanted, WantedMovie
from whatsnew.core.ports import TorrentSearch
from whatsnew.core.ranking import ORDERS, rank
from whatsnew.ui import format
from whatsnew.ui.messages import Download

CATEGORIES = ("tv", "movies", "anime", "all")


class SearchPane(Vertical):
    BINDINGS = [
        Binding("d", "download", "Download"),
        Binding("s", "next_order", "Sort"),
        Binding("c", "next_category", "Category"),
        Binding("down", "leave_box", show=False),  # the list handles its own arrows
    ]

    def __init__(self, search: TorrentSearch, quality: str) -> None:
        super().__init__()
        self._search = search
        self._category = CATEGORIES[0]
        self._order = "seeders"
        self._quality = quality
        self._wanted: Wanted | WantedMovie | None = None
        self._found: list[Torrent] = []
        self._shown: list[Torrent] = []
        self._note = ""

    def compose(self) -> ComposeResult:
        yield Input(placeholder="Press / to type, then Enter to search", id="search-box")
        yield Static(id="search-status", classes="status")
        yield DataTable(id="search-table", cursor_type="row")

    def on_mount(self) -> None:
        self.query_one(DataTable).add_columns("Name", "Size", "Seeders", "Age", "Source")
        self._show_status()

    def prefer(self, quality: str) -> None:
        self._quality = quality
        self._fill()

    def look_up(self, query: str, wanted: Wanted | WantedMovie | None, category: str) -> None:
        self._category = category
        self._wanted = wanted
        self.query_one(Input).value = query
        self._run(query)

    @on(Input.Submitted)
    def _submitted(self, event: Input.Submitted) -> None:
        if query := event.value.strip():
            self._wanted = None
            self._run(query)

    @work(exclusive=True)
    async def _run(self, query: str) -> None:
        table = self.query_one(DataTable)
        table.loading = True
        self._found, self._note = [], ""
        try:
            report = await self._search.search(query, self._category)
            self._found = list(report.torrents)
            if report.failed_sources:
                self._note = f" · no answer from {', '.join(report.failed_sources)}"
        except WhatsnewError as exc:
            self.notify(str(exc), severity="error", markup=False)
        finally:
            table.loading = False
        self._fill()
        table.focus()

    def _fill(self) -> None:
        self._shown = rank(self._found, self._order, self._quality)
        table = self.query_one(DataTable)
        table.clear()
        for index, t in enumerate(self._shown):
            seeders = Text(str(t.seeders), style="green" if t.seeders else "red", justify="right")
            size = Text(format.size(t.size_bytes), justify="right")
            table.add_row(Text(t.name), size, seeders, format.age(t.added), Text(t.source), key=str(index))
        self._show_status()

    def _show_status(self) -> None:
        count = f"{len(self._shown)} results · " if self._shown else "No results · "
        if not self.query_one(Input).value:
            count = ""
        quality = "" if self._quality == "any" else f" · {self._quality} first"
        text = f"{count}{self._category} · sorted by {self._order}{quality}{self._note}"
        self.query_one("#search-status", Static).update(Text(text))

    @on(DataTable.RowSelected)
    def _selected(self, event: DataTable.RowSelected) -> None:
        self._pick(event.cursor_row)

    def action_leave_box(self) -> None:
        self.query_one(DataTable).focus()

    def action_download(self) -> None:
        self._pick(self.query_one(DataTable).cursor_row)

    def _pick(self, row: int) -> None:
        if 0 <= row < len(self._shown):
            self.post_message(Download(self._shown[row], self._wanted))

    def action_next_order(self) -> None:
        names = list(ORDERS)
        self._order = names[(names.index(self._order) + 1) % len(names)]
        self._fill()

    def action_next_category(self) -> None:
        self._category = CATEGORIES[(CATEGORIES.index(self._category) + 1) % len(CATEGORIES)]
        self._show_status()
        if query := self.query_one(Input).value.strip():
            self._run(query)
