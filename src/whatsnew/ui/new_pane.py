"""The list of new shows."""

from rich.text import Text
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import DataTable, Static

from whatsnew.core.catalog import LIST_ORDERS, search_query, select_premieres
from whatsnew.core.errors import WhatsnewError
from whatsnew.core.following import Following
from whatsnew.core.models import Premiere, Wanted
from whatsnew.core.ports import Posters, Schedule
from whatsnew.core.settings import Settings
from whatsnew.ui.messages import FavouritesChanged, FindTorrents, Loaded
from whatsnew.ui.show_card import ShowCard


class NewPane(Horizontal):
    BINDINGS = [
        Binding("f", "follow", "Favourite"),
        Binding("s", "next_order", "Sort"),
        Binding("n", "toggle('_new_seasons')", "New seasons"),
        Binding("a", "toggle('_every_kind')", "All types"),
        Binding("l", "toggle('_every_language')", "All languages"),
        Binding("r", "refresh", "Refresh"),
    ]
    DEFAULT_CSS = """
    NewPane > Vertical { width: 2fr; }
    """

    def __init__(self, schedule: Schedule, posters: Posters, following: Following, settings: Settings) -> None:
        super().__init__()
        self._schedule = schedule
        self._posters = posters
        self._following = following
        self._settings = settings
        self._found: list[Premiere] = []
        self._rows: dict[str, Premiere] = {}
        self._order = LIST_ORDERS[0]
        self._new_seasons = False
        self._every_kind = False
        self._every_language = False

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(classes="status")
            yield DataTable(id="new-table", cursor_type="row")
        yield ShowCard(self._posters)

    def on_mount(self) -> None:
        self.query_one(DataTable).add_columns("", "Date", "Show", "Season", "Rating", "Type", "Where")
        self._load()

    def configure(self, settings: Settings) -> None:
        reload = (settings.days, settings.countries) != (self._settings.days, self._settings.countries)
        self._settings = settings
        if reload:
            self._load()
        else:
            self.fill()

    @work(exclusive=True)
    async def _load(self, refresh: bool = False) -> None:
        table = self.query_one(DataTable)
        table.loading = True
        try:
            self._found = await self._schedule.premieres(self._settings.days, self._settings.countries, refresh)
        except WhatsnewError as exc:
            self.notify(str(exc), severity="error", markup=False)
        finally:
            table.loading = False
        self.fill()
        self.post_message(Loaded("new"))

    def fill(self) -> None:
        shown = select_premieres(
            self._found,
            new_seasons=self._new_seasons,
            every_kind=self._every_kind,
            language=None if self._every_language else self._settings.language,
            order=self._order,
        )
        self._rows = {f"{p.show_id}-{p.season}": p for p in shown}
        table = self.query_one(DataTable)
        row = table.cursor_row
        table.clear()
        for key, p in self._rows.items():
            star = Text("★" if p.show_id in self._following else " ", style="yellow")
            kind = Text(", ".join(p.genres[:2]) or p.kind)
            rating = f"{p.rating:.1f}" if p.rating else "–"
            table.add_row(star, p.airdate, Text(p.name), f"S{p.season:02d}", rating, kind, Text(p.network), key=key)
        table.move_cursor(row=min(row, max(len(shown) - 1, 0)))
        self.query_one(".status", Static).update(self._status(len(shown)))
        if not shown:
            self.query_one(ShowCard).show(None)

    def _status(self, count: int) -> Text:
        what = "new shows and seasons" if self._new_seasons else "new shows"
        language = "every language" if self._every_language else self._settings.language
        kinds = "all types" if self._every_kind else "no talk shows, news or sports"
        return Text(f"{count} {what} · last {self._settings.days} days · {language} · {kinds} · sorted by {self._order}")

    def _selected(self) -> Premiere | None:
        row, shown = self.query_one(DataTable).cursor_row, list(self._rows.values())
        return shown[row] if 0 <= row < len(shown) else None

    @on(DataTable.RowHighlighted)
    def _describe(self, event: DataTable.RowHighlighted) -> None:
        if p := self._rows.get(event.row_key.value or ""):
            self.query_one(ShowCard).show(p)

    @on(DataTable.RowSelected)
    def _pick(self) -> None:
        if p := self._selected():
            self.post_message(FindTorrents(search_query(p), Wanted(p.show_id, p.name, p.season)))

    @work(group="follow")
    async def action_follow(self) -> None:
        p = self._selected()
        if p is None:
            return
        if p.show_id in self._following:
            self._following.unfollow(p.show_id)
        else:
            await self._following.follow(p.show_id, p.name, caught_up=False)
            self.notify(p.name, title="Added to favourites", markup=False)
        self.post_message(FavouritesChanged())

    async def action_toggle(self, attribute_name: str) -> None:
        setattr(self, attribute_name, not getattr(self, attribute_name))
        self.fill()

    def action_next_order(self) -> None:
        self._order = LIST_ORDERS[(LIST_ORDERS.index(self._order) + 1) % len(LIST_ORDERS)]
        self.fill()
        self.query_one(DataTable).move_cursor(row=0)

    def action_refresh(self) -> None:
        self._load(refresh=True)
