"""A small window to look up any show and follow it."""

from rich.text import Text
from textual import on, work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList

from whatsnew.core.errors import WhatsnewError
from whatsnew.core.following import Following
from whatsnew.core.models import Show


class AddShow(ModalScreen[Show | None]):
    BINDINGS = [Binding("escape", "dismiss(None)", "Cancel")]
    DEFAULT_CSS = """
    AddShow { align: center middle; }
    AddShow > Vertical { width: 80; height: 20; border: round $primary; background: $surface; padding: 1; }
    AddShow OptionList { height: 1fr; border: none; }
    """

    def __init__(self, following: Following) -> None:
        super().__init__()
        self._following = following
        self._found: list[Show] = []

    def compose(self) -> ComposeResult:
        with Vertical() as window:
            window.border_title = "Add a favourite"
            yield Input(placeholder="Name of the show, then press Enter")
            yield OptionList()

    @on(Input.Submitted)
    def _submitted(self, event: Input.Submitted) -> None:
        if name := event.value.strip():
            self._look_up(name)

    @work(exclusive=True)
    async def _look_up(self, name: str) -> None:
        try:
            self._found = await self._following.find(name)
        except WhatsnewError as exc:
            self.notify(str(exc), severity="error", markup=False)
            return
        options = self.query_one(OptionList)
        options.clear_options()
        for show in self._found:
            facts = " · ".join(f for f in (show.premiered[:4], show.network, show.status) if f)
            options.add_option(Text.assemble(show.name, "  ", (facts, "dim")))
        if self._found:
            options.highlighted = 0
            options.focus()
        else:
            self.notify("No show with that name", severity="warning")

    @on(OptionList.OptionSelected)
    def _picked(self, event: OptionList.OptionSelected) -> None:
        self.dismiss(self._found[event.option_index])
