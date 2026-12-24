"""The first page: new shows, or new movies after pressing m."""

from textual.app import ComposeResult
from textual.binding import Binding
from textual.widgets import ContentSwitcher, DataTable

from whatsnew.core.settings import Settings
from whatsnew.ui.movies_pane import MoviesPane
from whatsnew.ui.new_pane import NewPane


class NewPage(ContentSwitcher):
    BINDINGS = [Binding("m", "switch", "TV/movies")]

    def __init__(self, shows: NewPane, movies: MoviesPane) -> None:
        shows.id, movies.id = "shows", "movies"
        super().__init__(initial="shows")
        self._shows = shows
        self._movies = movies

    def compose(self) -> ComposeResult:
        yield self._shows
        yield self._movies

    def configure(self, settings: Settings) -> None:
        self._shows.configure(settings)
        self._movies.configure(settings)

    def focus_list(self) -> None:
        pane = self._movies if self.current == "movies" else self._shows
        pane.query_one(DataTable).focus()

    def action_switch(self) -> None:
        self.current = "shows" if self.current == "movies" else "movies"
        self.focus_list()
        if self.current == "movies":
            self._movies.first_visit()
