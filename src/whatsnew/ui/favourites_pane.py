"""Followed shows and awaited movies: what is out and not downloaded yet, and when the next one comes."""

from datetime import date

from rich.text import Text
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.widgets import DataTable, Static

from whatsnew.core.catalog import movie_query, release_name
from whatsnew.core.errors import WhatsnewError
from whatsnew.core.following import Following
from whatsnew.core.models import Followed, Movie, Show, Wanted, WantedMovie
from whatsnew.core.watchlist import Awaited, Watchlist
from whatsnew.ui.add_favourite import AddFavourite
from whatsnew.ui.messages import FavouritesChanged, FindTorrents, Loaded, Tell

RELOAD_SECONDS = 3600


class FavouritesPane(Vertical):
    BINDINGS = [
        Binding("n", "add", "Add show or movie"),
        Binding("m", "mark_seen", "Mark as seen"),
        Binding("x", "remove", "Remove"),
        Binding("r", "refresh", "Refresh"),
    ]

    def __init__(self, following: Following, watchlist: Watchlist) -> None:
        super().__init__()
        self._following = following
        self._watchlist = watchlist
        self._shows: list[Followed] = []
        self._movies: list[Awaited] = []
        self._shown: list[Followed | Awaited] = []

    def compose(self) -> ComposeResult:
        yield Static(classes="status")
        yield DataTable(id="favourites-table", cursor_type="row")

    def on_mount(self) -> None:
        self.query_one(DataTable).add_columns("Name", "To get", "Latest", "Next", "Status")
        self.load()
        self.set_interval(RELOAD_SECONDS, self.load)

    @work(exclusive=True)
    async def load(self, refresh: bool = False) -> None:
        """One list failing does not hide the other."""
        try:
            self._shows = await self._following.overview(refresh)
        except WhatsnewError as exc:
            self.notify(str(exc), severity="error", markup=False)
        try:
            self._movies = await self._watchlist.overview(refresh)
        except WhatsnewError as exc:
            self.notify(str(exc), severity="error", markup=False)
        self._fill()
        self.post_message(Loaded("favourites"))
        for name, episode in self._following.news(self._shows):
            self.post_message(Tell(f"New episode of {name}", f"{episode.code} {episode.name}"))
        for movie in self._watchlist.news(self._movies):
            self.post_message(Tell("Movie out now", movie.title))

    def _fill(self) -> None:
        self._shown = sorted([*self._shows, *self._movies], key=urgency)
        table = self.query_one(DataTable)
        row = table.cursor_row
        table.clear()
        for f in self._shown:
            table.add_row(*(show_cells(f) if isinstance(f, Followed) else movie_cells(f)))
        table.move_cursor(row=min(row, max(len(self._shown) - 1, 0)))
        episodes, movies = sum(len(f.unseen) for f in self._shows), sum(a.ready for a in self._movies)
        text = f"{len(self._shows)} shows, {len(self._movies)} movies · to get: {episodes} episodes, {movies} movies"
        empty = "No favourites yet. Press f on a new show or movie, or n here to add any other."
        self.query_one(".status", Static).update(text if self._shown else empty)

    def _selected(self) -> Followed | Awaited | None:
        row = self.query_one(DataTable).cursor_row
        return self._shown[row] if 0 <= row < len(self._shown) else None

    @on(DataTable.RowSelected)
    def _find(self) -> None:
        f = self._selected()
        if isinstance(f, Awaited):
            self.post_message(FindTorrents(movie_query(f.movie.title), WantedMovie(f.movie.movie_id), "movies"))
        elif f and (episode := f.unseen[0] if f.unseen else f.latest):
            query = f"{release_name(f.favourite.name)} {episode.code}"
            wanted = Wanted(f.favourite.show_id, f.favourite.name, episode.season, episode.number)
            self.post_message(FindTorrents(query, wanted))

    def action_mark_seen(self) -> None:
        f = self._selected()
        if isinstance(f, Awaited):
            self._watchlist.mark_got(f.movie.movie_id)
        elif f and f.latest:
            self._following.mark_seen(f.favourite.show_id, f.latest.key)
        self.load()

    def action_remove(self) -> None:
        f = self._selected()
        if isinstance(f, Awaited):
            self._watchlist.remove(f.movie.movie_id)
        elif f:
            self._following.unfollow(f.favourite.show_id)
        self.post_message(FavouritesChanged())

    def action_refresh(self) -> None:
        self.load(refresh=True)

    def action_add(self) -> None:
        def picked(found: Show | Movie | None) -> None:
            if found:
                self._add(found)

        self.app.push_screen(AddFavourite(self._following, self._watchlist), picked)

    @work(group="follow")
    async def _add(self, found: Show | Movie) -> None:
        try:
            if isinstance(found, Movie):
                await self._watchlist.add(found.movie_id, found.title)
            else:
                await self._following.follow(found.show_id, found.name, caught_up=True)
        except WhatsnewError as exc:
            self.notify(str(exc), severity="error", markup=False)
        self.post_message(FavouritesChanged())


def urgency(f: Followed | Awaited) -> tuple[bool, str, str]:
    """What can be downloaded first, then by when the next one comes."""
    if isinstance(f, Awaited):
        return (not f.ready, "9999" if f.out else f.movie.released or "9998", f.movie.title.casefold())
    return (not f.unseen, f.upcoming.airdate if f.upcoming else "9999", f.favourite.name.casefold())


def show_cells(f: Followed) -> tuple[Text, ...]:
    to_get = Text(f"● {len(f.unseen)} new" if f.unseen else "", style="bold green")
    if f.coming:
        to_get.append(f"{'  ' if f.unseen else ''}↓ {len(f.coming)} coming", style="not bold cyan")
    latest = f"{f.latest.code}  {f.latest.airdate}" if f.latest else "–"
    upcoming = f"{f.upcoming.code}  {when(f.upcoming.airdate)}" if f.upcoming else "–"
    return Text(f.favourite.name), to_get or nothing(), Text(latest), Text(upcoming), Text(f.status, style="dim")


def movie_cells(a: Awaited) -> tuple[Text, ...]:
    m = a.movie
    to_get = nothing()
    if m.transfer_id:
        to_get = Text("↓ coming", style="cyan")
    elif a.ready:
        to_get = Text("● out now", style="bold green")
    elif m.got:
        to_get = Text("✓ got it", style="dim")
    upcoming = "–" if a.out else when(m.released) if m.released else "no date yet"
    return Text(m.title), to_get, Text(m.released if a.out else "–"), Text(upcoming), Text("Movie", style="dim")


def nothing() -> Text:
    return Text("–", style="dim")


def when(day: str) -> str:
    days = (date.fromisoformat(day) - date.today()).days
    if days <= 0:
        return "today"
    return "tomorrow" if days == 1 else f"in {days} days" if days < 14 else day
