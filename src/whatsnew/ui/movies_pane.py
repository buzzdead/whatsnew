"""Movies that just came out for home viewing, or will soon."""

from rich.text import Text
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import DataTable, Static

from whatsnew.core.catalog import LIST_ORDERS, movie_query, select_movies
from whatsnew.core.errors import KeyRefusedError, WhatsnewError
from whatsnew.core.models import Movie, WantedMovie
from whatsnew.core.ports import MovieGuide, Posters
from whatsnew.core.settings import Settings
from whatsnew.core.watchlist import Watchlist
from whatsnew.ui.messages import FavouritesChanged, FindTorrents, Loaded
from whatsnew.ui.show_card import ShowCard

NEEDS_KEY = (
    "The movie list needs a free key from TMDB, one for each user. Get yours at themoviedb.org/settings/api, "
    "then paste it in Settings (press 5) and save."
)


class MoviesPane(Horizontal):
    BINDINGS = [
        Binding("f", "follow", "Favourite"),
        Binding("s", "next_order", "Sort"),
        Binding("u", "toggle_upcoming", "Coming soon"),
        Binding("l", "toggle_language", "All languages"),
        Binding("r", "refresh", "Refresh"),
    ]
    DEFAULT_CSS = """
    MoviesPane > Vertical { width: 2fr; }
    MoviesPane #movies-status { height: auto; }
    """

    def __init__(self, guide: MovieGuide, posters: Posters, watchlist: Watchlist, settings: Settings) -> None:
        super().__init__()
        self._guide = guide
        self._posters = posters
        self._watchlist = watchlist
        self._settings = settings
        self._found: list[Movie] = []
        self._problem = ""
        self._shown: list[Movie] = []
        self._order = LIST_ORDERS[0]
        self._upcoming = False
        self._every_language = False
        self._opened = False

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(id="movies-status", classes="status")
            yield DataTable(id="movies-table", cursor_type="row")
        yield ShowCard(self._posters)

    def on_mount(self) -> None:
        self.query_one(DataTable).add_columns("", "Date", "Movie", "Rating", "Type", "Language")

    def first_visit(self) -> None:
        """Nothing is asked of TMDB before someone looks at this list."""
        if not self._opened:
            self._opened = True
            self._load()

    def configure(self, settings: Settings) -> None:
        self._settings = settings
        if self._opened:
            self._load()

    @work(exclusive=True)
    async def _load(self, refresh: bool = False) -> None:
        s = self._settings
        self._found, problem = [], ""
        if not s.tmdb_key:
            self._problem = NEEDS_KEY
            self.fill()
            return
        table = self.query_one(DataTable)
        table.loading = True
        country = s.countries[0] if s.countries else "US"
        try:
            self._found = await self._guide.releases(
                s.tmdb_key, s.days, country, upcoming=self._upcoming, refresh=refresh
            )
        except KeyRefusedError as exc:
            problem = f"{exc}. {NEEDS_KEY}"
        except WhatsnewError as exc:
            problem = str(exc)
        finally:
            table.loading = False
        self._problem = problem
        self.fill()
        self.post_message(Loaded("new"))

    def fill(self) -> None:
        language = None if self._every_language else self._settings.language
        self._shown = select_movies(self._found, language=language, upcoming=self._upcoming, order=self._order)
        table = self.query_one(DataTable)
        row = table.cursor_row
        table.clear()
        for m in self._shown:
            rating = f"{m.rating:.1f}" if m.rating else "–"
            star = Text("★" if m.movie_id in self._watchlist else " ", style="yellow")
            table.add_row(star, m.released, Text(m.title), rating, Text(", ".join(m.genres[:2])), Text(m.language))
        table.move_cursor(row=min(row, max(len(self._shown) - 1, 0)))
        when = "coming soon" if self._upcoming else f"out in the last {self._settings.days} days"
        text = f"{len(self._shown)} movies {when}, digital or on disc · {language or 'every language'} · sorted by {self._order}"
        self.query_one("#movies-status", Static).update(Text(self._problem or text))
        if not self._shown:
            self.query_one(ShowCard).show(None)

    @on(DataTable.RowHighlighted)
    def _describe(self, event: DataTable.RowHighlighted) -> None:
        if 0 <= event.cursor_row < len(self._shown):
            self.query_one(ShowCard).show(self._shown[event.cursor_row])

    @on(DataTable.RowSelected)
    def _pick(self, event: DataTable.RowSelected) -> None:
        m = self._shown[event.cursor_row]
        self.post_message(FindTorrents(movie_query(m.title), WantedMovie(m.movie_id), "movies"))

    @work(group="follow")
    async def action_follow(self) -> None:
        row = self.query_one(DataTable).cursor_row
        if not 0 <= row < len(self._shown):
            return
        m = self._shown[row]
        try:
            if m.movie_id in self._watchlist:
                self._watchlist.remove(m.movie_id)
            else:
                await self._watchlist.add(m.movie_id, m.title)
                self.notify(m.title, title="Added to favourites", markup=False)
        except WhatsnewError as exc:
            self.notify(str(exc), severity="error", markup=False)
        self.post_message(FavouritesChanged())

    def action_next_order(self) -> None:
        self._order = LIST_ORDERS[(LIST_ORDERS.index(self._order) + 1) % len(LIST_ORDERS)]
        self.fill()
        self.query_one(DataTable).move_cursor(row=0)

    def action_toggle_upcoming(self) -> None:
        self._upcoming = not self._upcoming
        self._load()

    def action_toggle_language(self) -> None:
        self._every_language = not self._every_language
        self.fill()

    def action_refresh(self) -> None:
        self._load(refresh=True)
