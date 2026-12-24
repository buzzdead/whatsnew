"""Followed shows: what is out and not downloaded yet, and when the next episode comes."""

from datetime import date

from rich.text import Text
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.widgets import DataTable, Static

from whatsnew.core.catalog import release_name
from whatsnew.core.errors import WhatsnewError
from whatsnew.core.following import Following
from whatsnew.core.models import Episode, Followed, Show, Wanted
from whatsnew.ui.add_show import AddShow
from whatsnew.ui.messages import FavouritesChanged, FindTorrents, Loaded, Tell

RELOAD_SECONDS = 3600


class FavouritesPane(Vertical):
    BINDINGS = [
        Binding("n", "add", "Add a show"),
        Binding("m", "mark_seen", "Mark all as seen"),
        Binding("x", "unfollow", "Remove"),
        Binding("r", "refresh", "Refresh"),
    ]

    def __init__(self, following: Following) -> None:
        super().__init__()
        self._following = following
        self._shown: list[Followed] = []

    def compose(self) -> ComposeResult:
        yield Static(classes="status")
        yield DataTable(id="favourites-table", cursor_type="row")

    def on_mount(self) -> None:
        self.query_one(DataTable).add_columns("Show", "To get", "Latest", "Next", "Status")
        self.load()
        self.set_interval(RELOAD_SECONDS, self.load)

    @work(exclusive=True)
    async def load(self, refresh: bool = False) -> None:
        try:
            self._shown = await self._following.overview(refresh)
        except WhatsnewError as exc:
            self.notify(str(exc), severity="error", markup=False)
            return
        self._fill()
        self.post_message(Loaded("favourites"))
        for name, episode in self._following.news(self._shown):
            self.post_message(Tell(f"New episode of {name}", f"{episode.code} {episode.name}"))

    def _fill(self) -> None:
        table = self.query_one(DataTable)
        row = table.cursor_row
        table.clear()
        for f in self._shown:
            to_get = progress(f)
            latest = f"{f.latest.code}  {f.latest.airdate}" if f.latest else "–"
            coming = f"{f.upcoming.code}  {when(f.upcoming)}" if f.upcoming else "–"
            table.add_row(Text(f.favourite.name), to_get, latest, coming, Text(f.status, style="dim"))
        table.move_cursor(row=min(row, max(len(self._shown) - 1, 0)))
        waiting = sum(len(f.unseen) for f in self._shown)
        text = f"{len(self._shown)} shows · {waiting} episodes to get · enter finds the first one"
        empty = "No favourites yet. Press f on a new show, or n to add any other show."
        self.query_one(".status", Static).update(text if self._shown else empty)

    def _selected(self) -> Followed | None:
        row = self.query_one(DataTable).cursor_row
        return self._shown[row] if 0 <= row < len(self._shown) else None

    @on(DataTable.RowSelected)
    def _find(self) -> None:
        f = self._selected()
        episode = (f.unseen[0] if f.unseen else f.latest) if f else None
        if f and episode:
            query = f"{release_name(f.favourite.name)} {episode.code}"
            wanted = Wanted(f.favourite.show_id, f.favourite.name, episode.season, episode.number)
            self.post_message(FindTorrents(query, wanted))

    def action_mark_seen(self) -> None:
        if (f := self._selected()) and f.latest:
            self._following.mark_seen(f.favourite.show_id, f.latest.key)
            self.load()

    def action_unfollow(self) -> None:
        if f := self._selected():
            self._following.unfollow(f.favourite.show_id)
            self.post_message(FavouritesChanged())

    def action_refresh(self) -> None:
        self.load(refresh=True)

    def action_add(self) -> None:
        def picked(show: Show | None) -> None:
            if show:
                self._add(show)

        self.app.push_screen(AddShow(self._following), picked)

    @work(group="follow")
    async def _add(self, show: Show) -> None:
        try:
            await self._following.follow(show.show_id, show.name, caught_up=True)
        except WhatsnewError as exc:
            self.notify(str(exc), severity="error", markup=False)
        self.post_message(FavouritesChanged())


def progress(f: Followed) -> Text:
    text = Text(f"● {len(f.unseen)} new" if f.unseen else "", style="bold green")
    if f.coming:
        text.append(f"{'  ' if f.unseen else ''}↓ {len(f.coming)} coming", style="not bold cyan")
    return text if text.plain else Text("–", style="dim")


def when(episode: Episode) -> str:
    days = (date.fromisoformat(episode.airdate) - date.today()).days
    if days <= 0:
        return "today"
    return "tomorrow" if days == 1 else f"in {days} days" if days < 14 else episode.airdate
