"""A small window to look up any show or movie and follow it."""

import asyncio

from rich.text import Text
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList

from whatsnew.core.errors import WhatsnewError
from whatsnew.core.following import Following
from whatsnew.core.models import Movie, Show
from whatsnew.core.watchlist import Watchlist

EACH = 8  # so that shows do not push the movies out of sight


class AddFavourite(ModalScreen[Show | Movie | None]):
    BINDINGS = [Binding("escape", "dismiss(None)", "Cancel")]
    DEFAULT_CSS = """
    AddFavourite { align: center middle; }
    AddFavourite > Vertical { width: 90; height: 24; border: round $primary; background: $surface; padding: 1; }
    AddFavourite OptionList { height: 1fr; border: none; }
    """

    def __init__(self, following: Following, watchlist: Watchlist) -> None:
        super().__init__()
        self._following = following
        self._watchlist = watchlist
        self._found: list[Show | Movie] = []

    def compose(self) -> ComposeResult:
        with Vertical() as window:
            window.border_title = "Add a favourite"
            yield Input(placeholder="Name of a show or movie, then press Enter")
            yield OptionList()

    @on(Input.Submitted)
    def _submitted(self, event: Input.Submitted) -> None:
        if name := event.value.strip():
            self._look_up(name)

    @work(exclusive=True)
    async def _look_up(self, name: str) -> None:
        answers = await asyncio.gather(
            self._following.find(name), self._watchlist.find(name), return_exceptions=True
        )
        self._found = []
        for answer in answers:
            if isinstance(answer, WhatsnewError):
                self.notify(str(answer), severity="error", markup=False)
            elif isinstance(answer, BaseException):
                raise answer
            else:
                self._found += answer[:EACH]
        options = self.query_one(OptionList)
        options.clear_options()
        for found in self._found:
            options.add_option(describe(found))
        if self._found:
            options.highlighted = 0
            options.focus()
        else:
            self.notify("Nothing found with that name", severity="warning")

    @on(OptionList.OptionSelected)
    def _picked(self, event: OptionList.OptionSelected) -> None:
        self.dismiss(self._found[event.option_index])


def describe(found: Show | Movie) -> Text:
    if isinstance(found, Movie):
        return Text.assemble(("Movie  ", "magenta"), found.title, "  ", (found.released[:4], "dim"))
    facts = " · ".join(f for f in (found.premiered[:4], found.network, found.status) if f)
    return Text.assemble(("TV     ", "cyan"), found.name, "  ", (facts, "dim"))
