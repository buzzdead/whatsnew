"""Movies that just came out for home viewing, or will soon."""

from rich.text import Text
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import DataTable, Static

from whatsnew.core.catalog import LIST_ORDERS, movie_query, select_movies
from whatsnew.core.errors import KeyRefusedError, WhatsnewError
from whatsnew.core.models import Movie
from whatsnew.core.ports import MovieGuide, Posters
from whatsnew.core.settings import Settings
from whatsnew.ui.messages import FindTorrents, Loaded
from whatsnew.ui.show_card import ShowCard

NEEDS_KEY = (
    "The movie list needs a free key from TMDB, one for each user. Get yours at themoviedb.org/settings/api, "
    "then paste it in Settings (press 5) and save."
)


class MoviesPane(Horizontal):
    BINDINGS = [
        Binding("s", "next_order", "Sort"),
        Binding("u", "toggle_upcoming", "Coming soon"),
        Binding("l", "toggle_language", "All languages"),
        Binding("r", "refresh", "Refresh"),
    ]
    DEFAULT_CSS = """
    MoviesPane > Vertical { width: 2fr; }
    MoviesPane #movies-status { height: auto; }
    """

    def __init__(self, guide: MovieGuide, posters: Posters, settings: Settings) -> None:
        super().__init__()
        self._guide = guide
        self._posters = posters
        self._settings = settings
        self._found: list[Movie] = []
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
        self.query_one(DataTable).add_columns("Date", "Movie", "Rating", "Type", "Language")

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
            self._fill(NEEDS_KEY)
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
        self._fill(problem)
        self.post_message(Loaded("new"))

    def _fill(self, problem: str = "") -> None:
        language = None if self._every_language else self._settings.language
        self._shown = select_movies(self._found, language=language, upcoming=self._upcoming, order=self._order)
        table = self.query_one(DataTable)
        table.clear()
        for m in self._shown:
            rating = f"{m.rating:.1f}" if m.rating else "–"
            table.add_row(m.released, Text(m.title), rating, Text(", ".join(m.genres[:2])), Text(m.language))
        when = "coming soon" if self._upcoming else f"out in the last {self._settings.days} days"
        text = f"{len(self._shown)} movies {when}, digital or on disc · {language or 'every language'} · sorted by {self._order}"
        self.query_one("#movies-status", Static).update(Text(problem or text))
        if not self._shown:
            self.query_one(ShowCard).show(None)

    @on(DataTable.RowHighlighted)
    def _describe(self, event: DataTable.RowHighlighted) -> None:
        if 0 <= event.cursor_row < len(self._shown):
            self.query_one(ShowCard).show(self._shown[event.cursor_row])

    @on(DataTable.RowSelected)
    def _pick(self, event: DataTable.RowSelected) -> None:
        self.post_message(FindTorrents(movie_query(self._shown[event.cursor_row]), category="movies"))

    def action_next_order(self) -> None:
        self._order = LIST_ORDERS[(LIST_ORDERS.index(self._order) + 1) % len(LIST_ORDERS)]
        if self._found:
            self._fill()

    def action_toggle_upcoming(self) -> None:
        self._upcoming = not self._upcoming
        self._load()

    def action_toggle_language(self) -> None:
        self._every_language = not self._every_language
        if self._found:
            self._fill()

    def action_refresh(self) -> None:
        self._load(refresh=True)
