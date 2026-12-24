"""The first page: new shows or new movies, with c to switch like on the search page."""

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.widgets import ContentSwitcher, DataTable, Static

from whatsnew.core.settings import Settings
from whatsnew.ui.movies_pane import MoviesPane
from whatsnew.ui.new_pane import NewPane

LISTS = {"shows": "TV shows", "movies": "Movies"}


class NewPage(Vertical):
    BINDINGS = [Binding("c", "switch", "TV/movies")]
    DEFAULT_CSS = """
    NewPage > #new-switch { height: 1; padding: 0 1; margin-bottom: 1; }
    NewPage > ContentSwitcher { height: 1fr; }
    """

    def __init__(self, shows: NewPane, movies: MoviesPane) -> None:
        super().__init__()
        shows.id, movies.id = "shows", "movies"
        self._shows = shows
        self._movies = movies
        self._current = "shows"

    def compose(self) -> ComposeResult:
        yield Static(self._switch(), id="new-switch")
        with ContentSwitcher(initial=self._current):
            yield self._shows
            yield self._movies

    def _switch(self) -> Text:
        line = Text()
        for name, label in LISTS.items():
            line.append(f" {label} ", style="bold reverse" if name == self._current else "dim").append("  ")
        return line.append("c to switch", style="dim italic")

    def fill(self) -> None:
        self._shows.fill()
        self._movies.fill()

    def configure(self, settings: Settings) -> None:
        self._shows.configure(settings)
        self._movies.configure(settings)

    def focus_list(self) -> None:
        pane = self._movies if self._current == "movies" else self._shows
        pane.query_one(DataTable).focus()

    def action_switch(self) -> None:
        self._current = "shows" if self._current == "movies" else "movies"
        self.query_one(ContentSwitcher).current = self._current
        self.query_one("#new-switch", Static).update(self._switch())
        self.focus_list()
        if self._current == "movies":
            self._movies.first_visit()
